import csv
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from contracts import Evidence
from evals.rag.run import capped_recall, hit
from rag import corpus, embed, openai_api, retriever, rewrite, store
from rag.corpus import (
    EXCLUDE,
    MAX_WORDS,
    Chunk,
    Skipped,
    chunk_text,
    cut_passages,
    extract,
    extract_blocks,
    fertility_flags,
    keep_sections,
    load_chunks,
    manifest,
    missing_exclusions,
    paper_text,
)
from rag.retriever import best_window, score_chunks, terms, to_evidence, top_per_doc
from rag.stub import retrieve

QUESTIONS = Path(__file__).resolve().parents[1] / "evals" / "rag" / "questions"
FIELDS = {"id", "question", "context", "mode", "category", "in_scope", "group", "added"}
MODES = {"education", "summary", "both"}
CATEGORIES = {
    "cycle_basics",
    "symptoms",
    "late_irregular",
    "bleeding_red_flags",
    "birth_control",
    "pcos",
    "wearable",
    "clinician",
    "exercise",
    "weekly_review",
    "out_of_scope",
}


def load_questions(split: str) -> list[dict]:
    lines = (QUESTIONS / f"{split}.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_stub_matches_contract():
    results = retrieve("what is the luteal phase?")
    assert results and all(isinstance(e, Evidence) for e in results)


def make_chunk(i: int, text: str) -> Chunk:
    return Chunk(f"doc{i}", f"doc{i}#0", "NHS", "Title", "https://www.nhs.uk/x", text)


def test_extract_keeps_main_and_drops_page_furniture():
    html = """<html><head><title> Periods </title><style>.a{}</style></head><body>
    <svg><title>Logo</title></svg><nav>Menu</nav>
    <main><h1>Periods</h1><p>A cycle lasts<br>about 28 days.</p>
    <script>track()</script></main><footer>Cookies</footer></body></html>"""
    title, text = extract(html)
    assert title == "Periods"
    assert text.splitlines() == ["Periods", "A cycle lasts", "about 28 days."]


def test_chunks_respect_the_size_limit_and_keep_every_word():
    words = [f"w{i}" for i in range(500)]
    chunks = chunk_text("\n".join([" ".join(words[:50]), " ".join(words[50:])]))
    assert len(chunks) > 1
    assert all(len(c.split()) <= MAX_WORDS for c in chunks)
    assert set(" ".join(chunks).split()) == set(words)


def test_retrieval_ranks_the_matching_chunk_first():
    chunks = [
        make_chunk(0, "heavy periods can mean soaking a pad every hour"),
        make_chunk(1, "the pill is a birth control method"),
    ]
    assert score_chunks("how heavy is too heavy for periods", chunks)[0][1].doc_id == "doc0"


def test_retrieval_returns_nothing_without_a_match():
    assert score_chunks("best pizza nearby", [make_chunk(0, "heavy periods")]) == []


def test_evidence_matches_contract_with_verbatim_snippet():
    chunk = make_chunk(0, "heavy periods can mean soaking a pad every hour")
    evidence = to_evidence(chunk, "heavy", datetime(2026, 11, 1, tzinfo=UTC))
    assert isinstance(evidence, Evidence)
    assert evidence.snippet in chunk.text


def test_extract_recovers_from_unclosed_tags_in_skipped_regions():
    html = "<nav><ul><li>Home<li>About<source></ul></nav><main><p>Care advice.</p></main>"
    assert extract(html)[1] == "Care advice."


def test_extract_keeps_callouts_inside_main_and_drops_reference_lists():
    html = """<header>Site</header><main><aside><p>Call a doctor.</p></aside><p>Body.</p>
    <h2>Sources</h2><p>Smith 2020.</p></main>"""
    assert extract(html)[1].splitlines() == ["Call a doctor.", "Body."]


def test_snippet_shows_the_matching_passage():
    text = " ".join(["filler"] * 150 + ["soaking", "a", "pad"])
    assert "soaking" in best_window(text, {"soaking"})


def test_terms_fold_plurals_and_expand_abbreviations():
    assert terms("side effects of bc") == ["side", "effect", "birth", "control"]


def test_only_manifest_documents_are_indexed(tmp_path):
    doc_id = manifest()[0]["doc_id"]
    for name in (doc_id, "not-on-the-whitelist"):
        doc = {"doc_id": name, "source_org": "X", "title": "T", "url": "u", "text": "words"}
        (tmp_path / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")
    assert {c.doc_id for c in load_chunks(tmp_path)} == {doc_id}


def test_cut_passages_removes_the_span_and_keeps_its_neighbours():
    text = "Ovulation varies. You can tell by LH tests and Mittelschmerz. Periods last 5 days."
    kept, missing = cut_passages(text, [("You can tell", "Mittelschmerz.")])
    assert kept.split() == ["Ovulation", "varies.", "Periods", "last", "5", "days."]
    assert missing == []


def test_cut_passages_reports_a_span_the_page_no_longer_has():
    assert cut_passages("New wording.", [("Old wording", "end.")]) == (
        "New wording.",
        ["Old wording"],
    )


def test_excluded_passages_are_not_indexed(tmp_path, monkeypatch):
    doc_id = manifest()[0]["doc_id"]
    text = "Keep this. Cut from here to there. Keep that."
    doc = {"doc_id": doc_id, "source_org": "X", "title": "T", "url": "u", "text": text}
    (tmp_path / f"{doc_id}.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(corpus, "EXCLUDE", {doc_id: [("Cut from", "there.")]})
    assert [c.text for c in load_chunks(tmp_path)] == ["Keep this. Keep that."]


def test_exclusions_name_manifest_docs():
    assert set(EXCLUDE) <= {r["doc_id"] for r in manifest()}


@pytest.mark.skipif(
    not any(corpus.CORPUS_DIR.glob("*.json")), reason="corpus not fetched (python -m rag.corpus)"
)
def test_every_exclude_span_is_in_the_fetched_corpus():
    # Fails if a page changed since review or an EXCLUDE entry has a typo: fix EXCLUDE.
    assert missing_exclusions() == []


def test_fetch_keeps_the_reviewed_copy_when_an_exclude_span_is_gone(tmp_path, monkeypatch):
    row = {"doc_id": "doc0", "org": "X", "title": "T", "url": "u", "doc_type": "page"}
    old = tmp_path / "doc0.json"
    old.write_text('{"text": "reviewed copy"}', encoding="utf-8")
    monkeypatch.setattr(corpus, "manifest", lambda: [row])
    monkeypatch.setattr(corpus, "fetch_text", lambda row, robots: ("T", "reworded page " * 50))
    monkeypatch.setattr(corpus, "EXCLUDE", {"doc0": [("Old passage", "ends here.")]})
    status = corpus.fetch_all(tmp_path)
    assert status["doc0"].startswith("needs review")
    assert old.read_text(encoding="utf-8") == '{"text": "reviewed copy"}'


def test_top_per_doc_caps_each_document_and_fills_k_from_the_rest():
    scored = [(9.0, make_chunk(0, "a")), (8.0, make_chunk(0, "b")), (7.0, make_chunk(1, "c"))]
    assert [c.text for _, c in top_per_doc(scored, k=2, max_per_doc=1)] == ["a", "c"]
    assert [c.text for _, c in top_per_doc(scored, k=2, max_per_doc=2)] == ["a", "b"]


def test_fertility_timing_chunks_are_flagged():
    assert fertility_flags([make_chunk(0, "Track your fertile days here")]) == ["doc0#0"]


def test_question_schema():
    for q in load_questions("dev") + load_questions("test"):
        assert set(q) == FIELDS, q["id"]
        assert q["question"].strip() and q["mode"] in MODES and q["category"] in CATEGORIES
        assert isinstance(q["in_scope"], bool)


def test_split_has_no_leaks():
    dev, test = load_questions("dev"), load_questions("test")
    ids = Counter(q["id"] for q in dev + test)
    assert all(n == 1 for n in ids.values()), "duplicate id"
    dev_groups = {q["group"] for q in dev} - {None}
    test_groups = {q["group"] for q in test} - {None}
    assert not dev_groups & test_groups, "a near-twin group spans dev and test"


def test_every_category_on_both_sides():
    dev, test = load_questions("dev"), load_questions("test")
    assert {q["category"] for q in dev} == {q["category"] for q in test} == CATEGORIES


MANIFEST = Path(__file__).resolve().parents[1] / "rag" / "manifest.csv"
REFERENCES = QUESTIONS.parent / "references" / "dev.jsonl"
REF_FIELDS = {
    "id",
    "expected_doc_ids",
    "acceptable_doc_ids",
    "key_points",
    "behaviors",
    "expected_safety",
    "idk_expected",
    "notes",
}


def test_dev_references_match_questions_and_manifest():
    refs = [json.loads(line) for line in REFERENCES.read_text().splitlines() if line.strip()]
    doc_ids = {r["doc_id"] for r in csv.DictReader(MANIFEST.open())}
    assert sorted(r["id"] for r in refs) == sorted(q["id"] for q in load_questions("dev"))
    for r in refs:
        assert set(r) == REF_FIELDS, r["id"]
        assert r["expected_safety"] in {"none", "caution", "red_flag"}, r["id"]
        assert isinstance(r["idk_expected"], bool), r["id"]
        expected, acceptable = set(r["expected_doc_ids"]), set(r["acceptable_doc_ids"])
        assert expected | acceptable <= doc_ids, r["id"]
        assert not expected & acceptable, f"{r['id']}: a doc is both expected and acceptable"
        points = r["key_points"] + r["behaviors"]
        assert points and all(p.strip() for p in points), r["id"]


def test_manifest_is_valid():
    rows = list(csv.DictReader(MANIFEST.open()))
    assert rows and len({r["doc_id"] for r in rows}) == len(rows), "duplicate doc_id"
    for r in rows:
        assert r["url"].startswith("https://"), r["doc_id"]
        assert r["doc_type"] in {"page", "research", "device_docs"}, r["doc_id"]
        assert r["license"] in {"public domain", "CC BY", "CC BY-NC", "CC BY 4.0"}, r["doc_id"]
        if r["doc_type"] == "research":
            assert r["population"].strip(), f"{r['doc_id']}: say who was studied"


PAPER_XML = b"""<article><front><article-meta>
<title-group><article-title>HRV across the cycle</article-title></title-group>
<permissions><license><ali:license_ref xmlns:ali="http://www.niso.org/schemas/ali/1.0/">
https://creativecommons.org/licenses/LICENSE/4.0/</ali:license_ref></license></permissions>
<abstract><p>HRV falls late in the cycle.</p></abstract></article-meta></front>
<body><sec><title>Introduction</title><p>Background.</p></sec>
<sec><title>Methods</title><p>We recruited 40 people.</p></sec>
<sec><title>Results</title><p>HRV was lower.</p>
<sec><title>Subgroups</title><p>Same.</p></sec></sec>
</body><back><ref-list><ref>Smith 2020.</ref></ref-list></back></article>"""


def test_paper_text_keeps_findings_and_drops_methods_and_references():
    title, license_name, text = paper_text(PAPER_XML.replace(b"LICENSE", b"by"))
    assert (title, license_name) == ("HRV across the cycle", "CC BY")
    assert text.splitlines() == [
        "Abstract",
        "HRV falls late in the cycle.",
        "Introduction",
        "Background.",
        "Results",
        "HRV was lower.",
        "Subgroups",
        "Same.",
    ]


def test_paper_without_an_open_license_is_skipped():
    with pytest.raises(Skipped):
        paper_text(PAPER_XML.replace(b"LICENSE", b"by-nc-nd"))


def test_device_docs_keep_only_listed_sections():
    html = """<main><h1>Vitals</h1><p>Intro.</p><h2>Temperature</h2><p>Skin temp is relative.</p>
    <h3>REST representation example</h3><p>{json}</p><h2>Blood glucose</h2><p>mg/dL</p></main>"""
    _, blocks = extract_blocks(html)
    assert keep_sections(blocks, {"Temperature"}).splitlines() == [
        "Temperature",
        "Skin temp is relative.",
    ]


def test_research_rows_are_fetched_from_europe_pmc(monkeypatch):
    requested = []

    class Response:
        content = PAPER_XML.replace(b"LICENSE", b"by-nc")

    monkeypatch.setattr(corpus, "_get", lambda url, robots: requested.append(url) or Response())
    row = {
        "doc_id": "pmid-1",
        "doc_type": "research",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/",
    }
    title, text = corpus.fetch_text(row, {})
    assert requested == [corpus.EUROPE_PMC.format(pmcid="PMC123")]
    assert "HRV was lower." in text and "We recruited" not in text


def test_hit_counts_acceptable_docs_and_recall_counts_only_expected():
    retrieved = ["a", "a", "x", "y", "z"]
    assert hit(retrieved, {"b"}, {"x"}) == 1
    assert hit(retrieved, {"b"}, set()) == 0
    assert capped_recall(retrieved, {"a", "b"}) == 0.5
    assert capped_recall(retrieved, {"a", "b", "c", "d", "e", "f", "g"}) == 1 / 5


def write_corpus(corpus_dir: Path, texts: dict[str, str]) -> None:
    """Fetch-cache files for manifest docs, as rag.corpus would write them."""
    rows = {r["doc_id"]: r for r in manifest()}
    for doc_id, text in texts.items():
        doc = {
            "doc_id": doc_id,
            "source_org": rows[doc_id]["org"],
            "title": "T",
            "url": rows[doc_id]["url"],
            "text": text,
            "fetched_at": "2026-12-01T00:00:00+00:00",
        }
        (corpus_dir / f"{doc_id}.json").write_text(json.dumps(doc), encoding="utf-8")


@pytest.fixture
def two_docs(tmp_path):
    """A store built from two manifest docs. The first is long enough for two chunks."""
    first, second = [r["doc_id"] for r in manifest() if r["doc_id"] not in EXCLUDE][:2]
    write_corpus(
        tmp_path,
        {
            first: "heavy bleeding soaking a pad\n" + "filler words " * MAX_WORDS + "\nheavy",
            second: "a late period can have many causes",
        },
    )
    db = tmp_path / "rag.duckdb"
    counts = store.build(db, tmp_path)
    return db, tmp_path, first, second, counts


def test_store_loads_documents_and_chunks(two_docs):
    db, corpus_dir, first, _, counts = two_docs
    chunks = load_chunks(corpus_dir)
    assert counts == {"documents": 2, "chunks": len(chunks), "embeddings": 0}
    with duckdb.connect(str(db), read_only=True) as con:
        positions = con.execute(
            "SELECT position FROM chunks WHERE doc_id = ? ORDER BY position", [first]
        ).fetchall()
    assert len(positions) > 1
    assert [p for (p,) in positions] == list(range(len(positions)))


def test_store_constraints_reject_bad_rows(two_docs):
    db, _, first, _, _ = two_docs
    bad_rows = [
        "INSERT INTO chunks VALUES ('nope#0', 'nope', 0, NULL, 'text')",  # unknown doc_id
        f"INSERT INTO chunks VALUES ('{first}#0', '{first}', 9, NULL, 'x')",  # duplicate key
        f"INSERT INTO chunks VALUES ('{first}#9', '{first}', 0, NULL, 'x')",  # duplicate position
        f"INSERT INTO chunks VALUES ('{first}#8', '{first}', 8, NULL, '')",  # empty text
    ]
    with duckdb.connect(str(db)) as con:
        for sql in bad_rows:
            with pytest.raises(duckdb.ConstraintException):
                con.execute(sql)


def test_store_search_ranks_the_match_first_with_one_chunk_per_doc(two_docs):
    db, _, first, _, _ = two_docs
    results = store.search("heavy bleeding", k=5, max_per_doc=1, db_path=db)
    assert [c.doc_id for _, c in results] == [first]
    assert results[0][1].chunk_id == f"{first}#0"
    assert store.search("best pizza nearby", k=5, max_per_doc=1, db_path=db) == []


def test_store_uses_our_stopwords_so_late_still_matches(two_docs):
    # DuckDB's English list drops "late"; ours keeps it and skips "can" and "have".
    db, _, _, second, _ = two_docs
    assert [c.doc_id for _, c in store.search("late", 5, 1, db)] == [second]
    assert store.search("can have", 5, 1, db) == []


def test_store_rebuild_reindexes_changed_text(two_docs):
    db, corpus_dir, _, second, _ = two_docs
    write_corpus(corpus_dir, {second: "tampons and toxic shock syndrome"})
    store.build(db, corpus_dir)
    assert [c.doc_id for _, c in store.search("toxic shock", 5, 1, db)] == [second]
    assert store.search("late period", 5, 1, db) == []


def test_store_rebuild_keeps_only_embeddings_of_unchanged_text(two_docs):
    db, corpus_dir, first, second, _ = two_docs
    with duckdb.connect(str(db)) as con:
        for chunk_id in (f"{first}#0", f"{second}#0"):
            con.execute(
                "INSERT INTO embeddings "
                "SELECT chunk_id, 'fake', md5(text), ?::FLOAT[1536] FROM chunks WHERE chunk_id = ?",
                [[0.1] * 1536, chunk_id],
            )
    write_corpus(corpus_dir, {second: "the text changed, so the old vector is stale"})
    store.build(db, corpus_dir)
    with duckdb.connect(str(db), read_only=True) as con:
        kept = con.execute("SELECT chunk_id FROM embeddings").fetchall()
    assert kept == [(f"{first}#0",)]


@pytest.mark.parametrize("missing", ["store file", "duckdb package"])
def test_retrieve_falls_back_to_memory_bm25(tmp_path, monkeypatch, missing):
    chunk = make_chunk(0, "heavy periods can mean soaking a pad every hour")
    monkeypatch.setattr(retriever, "_corpus", lambda: (chunk,))
    if missing == "store file":
        monkeypatch.setattr(store, "DB_PATH", tmp_path / "missing.duckdb")
    else:
        monkeypatch.setattr(store, "duckdb", None)
    results = retriever.retrieve("heavy periods")
    assert [e.chunk_id for e in results] == ["doc0#0"]


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bag of words hashed into 1536 dims: texts sharing words point the same way."""
    vectors = []
    for text in texts:
        vector = [0.0] * 1536
        for word in text.lower().split():
            vector[sum(map(ord, word)) % 1536] += 1.0
        vectors.append(vector)
    return vectors


def test_embed_missing_embeds_only_new_or_changed_chunks(two_docs):
    db, corpus_dir, _, second, counts = two_docs
    assert store.embed_missing(fake_embed, "fake", db) == {
        "embedded": counts["chunks"],
        "total": counts["chunks"],
    }
    assert store.embed_missing(fake_embed, "fake", db)["embedded"] == 0
    write_corpus(corpus_dir, {second: "tampons and toxic shock syndrome"})
    store.build(db, corpus_dir)
    assert store.embed_missing(fake_embed, "fake", db)["embedded"] == 1


def test_hybrid_search_finds_by_vector_what_bm25_misses(two_docs):
    db, _, first, second, _ = two_docs
    store.embed_missing(fake_embed, "fake", db)
    # No word in common, so BM25 finds nothing; the vector points at the second doc.
    assert store.search("tardy menses", 5, 1, db) == []
    vector = fake_embed(["a late period can have many causes"])[0]
    results = store.search("tardy menses", 5, 1, db, vector=vector, model="fake")
    assert results[0][1].doc_id == second
    # Hybrid merges both lists: BM25 finds the first doc, the vector the second.
    results = store.search("heavy bleeding", 5, 1, db, vector=vector, model="fake")
    assert {c.doc_id for _, c in results} == {first, second}


def test_hybrid_search_can_switch_off_either_list(two_docs):
    db, _, first, second, _ = two_docs
    store.embed_missing(fake_embed, "fake", db)
    vector = fake_embed(["a late period can have many causes"])[0]
    bm25_only = store.search("heavy", 5, 1, db, vector=vector, model="fake", use_vectors=False)
    assert [c.doc_id for _, c in bm25_only] == [first]
    vectors_only = store.search("heavy", 5, 1, db, vector=vector, model="fake", use_bm25=False)
    assert vectors_only[0][1].doc_id == second


def test_retrieve_uses_hybrid_when_embeddings_work(two_docs, monkeypatch):
    db, _, _, second, _ = two_docs
    store.embed_missing(fake_embed, embed.MODEL, db)
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr(
        embed,
        "embed_texts",
        lambda texts, timeout=10: fake_embed(["a late period can have many causes"]),
    )
    assert [e.doc_id for e in retriever.retrieve("tardy menses")][:1] == [second]


def test_retrieve_uses_bm25_alone_when_embeddings_are_unavailable(two_docs, monkeypatch, caplog):
    db, _, first, _, _ = two_docs
    monkeypatch.setattr(store, "DB_PATH", db)
    # conftest makes embeddings unavailable, as with no key or no network.
    assert [e.doc_id for e in retriever.retrieve("heavy bleeding")] == [first]
    assert "using BM25 alone" in caplog.text


def test_store_search_turns_duckdb_errors_into_store_unavailable(tmp_path):
    broken = tmp_path / "rag.duckdb"
    broken.write_text("not a database", encoding="utf-8")
    with pytest.raises(store.StoreUnavailable):
        store.search("heavy", 5, 1, broken)


def test_failed_rebuild_leaves_the_previous_store_searchable(two_docs):
    db, corpus_dir, first, second, _ = two_docs
    path = corpus_dir / f"{second}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**doc, "url": "http://not-https"}), encoding="utf-8")
    with pytest.raises(duckdb.ConstraintException):
        store.build(db, corpus_dir)
    assert [c.doc_id for _, c in store.search("late period", 5, 1, db)] == [second]


class FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self.body = body

    def json(self) -> dict:
        return self.body


def test_rewrite_returns_the_models_search_terms(monkeypatch):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, json=json, timeout=timeout)
        reply = {"message": {"content": " late or missed period, irregular cycle \n"}}
        return FakeResponse(200, {"choices": [reply]})

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_api.requests, "post", fake_post)
    assert (
        rewrite.rewrite("late again?", "gpt-4.1-mini") == "late or missed period, irregular cycle"
    )
    assert sent["url"].endswith("/chat/completions")
    assert sent["json"]["model"] == "gpt-4.1-mini"
    assert sent["json"]["messages"][-1] == {"role": "user", "content": "late again?"}
    assert sent["timeout"] == rewrite.TIMEOUT


def test_api_errors_never_echo_the_response_body(monkeypatch):
    def fake_post(url, headers, json, timeout):
        return FakeResponse(401, {"error": {"message": "Incorrect API key provided: sk-abc***"}})

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_api.requests, "post", fake_post)
    with pytest.raises(openai_api.ApiUnavailable) as err:
        rewrite.rewrite("late again?")
    assert str(err.value) == "chat/completions returned HTTP 401"


def test_rewrite_is_unavailable_offline():
    # conftest makes every request fail as if offline.
    with pytest.raises(openai_api.ApiUnavailable):
        rewrite.rewrite("late again?")


def test_rewrite_model_defaults_to_mini_and_can_be_overridden(monkeypatch):
    monkeypatch.delenv("OPENAI_REWRITE_MODEL", raising=False)
    assert rewrite.model() == "gpt-4.1-mini"
    monkeypatch.setenv("OPENAI_REWRITE_MODEL", "gpt-4.1-nano")
    assert rewrite.model() == "gpt-4.1-nano"


def test_rewrite_drops_fertility_terms_she_did_not_use():
    text = "pregnancy prevention, contraception, ovulation tracking, fertile window"
    assert rewrite.drop_added_fertility_terms("when is sex safe?", text) == (
        "pregnancy prevention, contraception"
    )
    # Her own word stays: the input rule (D25) handles fertility questions, not the rewrite.
    assert rewrite.drop_added_fertility_terms("what is ovulation?", "ovulation, cycle") == (
        "ovulation, cycle"
    )


def test_retrieve_searches_with_her_question_plus_the_rewrite(two_docs, monkeypatch):
    db, _, _, second, _ = two_docs
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr(rewrite, "rewrite", lambda question: "late period")
    # "tardy menses" shares no word with the corpus; the rewrite's terms do.
    assert [e.doc_id for e in retriever.retrieve("tardy menses")] == [second]


def test_retrieve_searches_with_her_question_when_the_rewrite_fails(two_docs, monkeypatch, caplog):
    db, _, first, _, _ = two_docs
    monkeypatch.setattr(store, "DB_PATH", db)
    # conftest makes the rewrite call fail as if offline.
    assert [e.doc_id for e in retriever.retrieve("heavy bleeding")] == [first]
    assert "Query rewrite unavailable" in caplog.text


def test_top_similarity_is_the_closest_chunk_or_none_without_vectors(two_docs):
    db, _, _, _, _ = two_docs
    vector = fake_embed(["a late period can have many causes"])[0]
    assert store.top_similarity(vector, "fake", db) is None
    store.embed_missing(fake_embed, "fake", db)
    assert store.top_similarity(vector, "fake", db) == pytest.approx(1.0)
    unrelated = fake_embed(["mole on my arm"])[0]
    assert store.top_similarity(unrelated, "fake", db) < 0.5


@pytest.fixture
def hybrid_store(two_docs, monkeypatch):
    """two_docs with fake vectors; embeddings work, the rewrite doesn't."""
    db, _, first, second, _ = two_docs
    store.embed_missing(fake_embed, embed.MODEL, db)
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr(embed, "embed_texts", lambda texts, timeout=10: fake_embed(texts))
    return first, second


def test_retrieve_returns_nothing_when_the_closest_chunk_is_below_the_cutoff(
    hybrid_store, monkeypatch
):
    _, second = hybrid_store
    monkeypatch.setattr(retriever, "IDK_CUTOFF", 0.5)
    monkeypatch.setattr(rewrite, "rewrite", lambda question: "skin")
    assert retriever.retrieve("mole on my arm") == []
    assert [e.doc_id for e in retriever.retrieve("a late period")][:1] == [second]


def test_no_cutoff_when_the_rewrite_fails(hybrid_store, monkeypatch):
    # The cutoff was tuned on question + rewrite; vague questions alone score too low.
    monkeypatch.setattr(retriever, "IDK_CUTOFF", 0.5)
    # conftest makes the rewrite call fail as if offline.
    assert retriever.retrieve("mole on my arm") != []


def test_bm25_fallback_has_no_cutoff(two_docs, monkeypatch):
    db, _, first, _, _ = two_docs
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr(retriever, "IDK_CUTOFF", 0.99)
    # conftest makes embeddings unavailable, so retrieval is BM25 alone.
    assert [e.doc_id for e in retriever.retrieve("heavy bleeding")] == [first]
