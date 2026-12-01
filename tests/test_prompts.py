from src.prompts import build_retry_prompt, build_user_prompt, parse_llm_output


def test_plain_sql():
    assert parse_llm_output("SELECT 1").sql == "SELECT 1"


def test_fenced_sql():
    assert parse_llm_output("```sql\nSELECT 1;\n```").sql == "SELECT 1;"


def test_prose_before_sql():
    assert parse_llm_output("Here is the query:\nSELECT 2").sql.startswith("SELECT 2")


def test_unanswerable():
    p = parse_llm_output("UNANSWERABLE: Phone number maujood nahi hai.")
    assert p.unanswerable and "Phone" in p.reason
    assert parse_llm_output("```\nunanswerable - kuch nahi\n```").unanswerable


def test_prompt_assembly():
    u = build_user_prompt("SCHEMA", "Kitne orders hain?", few_shot=True)
    assert "EXAMPLES" in u and u.rstrip().endswith("SQL:") and "Kitne orders hain?" in u
    r = build_retry_prompt("SCHEMA", "Kitne orders hain?", True, "SELECT bad", "column does not exist")
    assert "SELECT bad" in r and "column does not exist" in r and r.rstrip().endswith("SQL:")
