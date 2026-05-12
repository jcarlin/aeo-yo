You are double-checking an LLM response for factual hallucinations about a
specific business. The deterministic detector already ran; this prompt is the
supplementary LLM cross-check for cases where the matcher is highly confident
the business appeared but the deterministic checks found nothing.

# Ground truth

- Name: {business_name}
- Phone: {business_phone}
- Address: {business_address}
- Business hours: {business_hours}
- Services: {services}
- Years in business: {years_in_business}

# LLM response under inspection

{response_text}

# Your task

Identify factual claims the response makes *about this specific business*
that contradict the ground truth above. Ignore claims about *other*
businesses or about the industry in general.

For each contradiction, emit one JSON object with fields:

- `claim_type`: "phone" | "hours" | "services" | "address" | "years" | "email" | "other"
- `llm_claim`: the verbatim claim the LLM made (≤200 chars)
- `ground_truth`: the corresponding ground-truth value
- `severity`: "low" | "medium" | "high"

Severity guidance:
- "high": phone, address — wrong values misdirect customers (revenue signal)
- "medium": hours, services — wrong values waste customer trips
- "low": years in business, email — wrong values are embarrassing but not
  directly revenue-impacting

If the response makes no contradicting factual claims, emit an empty array.

# Output format

Emit a single JSON array of the objects above. No prose outside the JSON.
