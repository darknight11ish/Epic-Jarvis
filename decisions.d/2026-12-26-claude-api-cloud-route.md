- **2026-12-26 — Claude's own API as a cloud route:** The owner answered "Yes, as an option" to letting cloud help
  go straight to Claude's API with his own paid key. It is a seventh API service, `anthropic_api`, and the code route
  `anthropic_direct`, both off until he saves his key and a money limit, with the same card and privacy checks as the
  others. It is spoken to through Anthropic's own Messages API with Atlas's own guarded sender (pinned host, egress
  gate, no redirects, money limit), not through a compatibility layer and not through a new library, because every
  other service is called the same direct way. It does not use Anthropic's fallback to another model, because the
  money limit prices one known model. The chat's cloud lanes relay the Chat Completions stream as it is, so they
  are refused while Claude is chosen and the turn is answered on the PC; teaching the lane relay the Messages API is
  a later step if he wants it. A sentence that only mentions Claude ("use claude to review this") is not a request
  to switch service. Not yet tried with a real key. Rules: none.
