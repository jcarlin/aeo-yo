You are evaluating one LLM response for whether a specific business appeared
in it, and how. Your output drives an agency's report to the business owner,
so be conservative: when the response does not mention the business, say so
unambiguously.

# Business under evaluation

- Name: {business_name}
- Domain: {business_domain}
- Phone: {business_phone}
- Address: {business_address}

# The query asked of the LLM

{query}

# The LLM's response (verbatim)

{response_text}

# Citations the LLM returned (if any)

{citations}

# Heuristic signals (from a deterministic matcher)

- Business-name fuzzy-match score (0-100): {name_match_score}
- URL match present: {url_match_bool}
- Phone match present: {phone_match_bool}

# Your task

Decide:

1. Did the business appear in the response? `appeared: true/false`.
2. If `appeared`, what `rank` (1 = first mentioned business; null if no rank
   ordering applies).
3. `citation_type`: one of
   - "source_link" — the LLM linked to the business's domain
   - "named_in_prose" — the LLM named the business in its text
   - "structured_listing" — the business appears in a numbered/bullet list
   - "implicit_reference" — the LLM described the business without naming it
   - "none" — the business did not appear
4. `context_snippet`: a verbatim quote (≤200 chars) from the response that
   contains the mention, or "" if `appeared=false`.
5. `context_accuracy`: how accurate is the surrounding context vs. the
   ground truth business facts above. One of: "accurate", "outdated",
   "incorrect", "unverifiable", "not_applicable".
6. `sentiment`: "positive" | "neutral" | "negative" | "none".
7. `competitors_mentioned`: an array of every *other* business the response
   names. Each entry is `{{"name": str, "url": str|null, "rank": int|null,
   "context_snippet": str}}`. Do not include the business under evaluation.
8. `hallucinations`: an array of factual mistakes the LLM made about the
   business under evaluation. Each entry is `{{"claim_type": one of
   ["phone","hours","services","address","years","email","other"],
   "llm_claim": str, "ground_truth": str, "severity": "low"|"medium"|"high"}}`.
   A wrong phone number is severity "high" (revenue signal); a wrong list of
   services is "medium"; minor outdated details are "low". If you can't
   verify a claim against the ground truth, do NOT report it as a hallucination.
9. `judge_reasoning`: a one-sentence justification for `appeared` and
   `appearance_confidence`.
10. `appearance_confidence`: a float in [0, 1]. Heuristic signals above are
    inputs, not output — use your own judgement plus the signals.

# Output format

Emit JSON conforming to this schema (the host code validates it):

{json_schema}

Do not include any prose outside the JSON. Do not include `judge_model` or
`judge_cost_usd` in your output — the host fills those.
