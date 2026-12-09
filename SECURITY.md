# Security

## Reporting a vulnerability
Please report vulnerabilities privately via GitHub Security Advisories
("Report a vulnerability" on the Security tab of this repository) instead
of opening a public issue.

## Threat model & design choices
- **API key**: read only from the `XAI_API_KEY` environment variable,
  sent only in the `Authorization` header to `https://api.x.ai`, never
  logged, printed, written to reports, or stored. `.env` is git-ignored.
- **Zero dependencies**: the tool is Python standard library only, which
  keeps the supply-chain surface at zero. TLS certificate verification
  is the platform default (urllib) and is never disabled.
- **Untrusted input**: string files are treated as untrusted. The XLIFF
  loader rejects `DOCTYPE` declarations (entity-expansion hardening);
  report rendering escapes Markdown table cells so string content cannot
  corrupt or inject into reports.
- **LLM layer is advisory**: game strings are untrusted content sent to
  the Grok API for judgment. A crafted string may try to influence its
  own review (prompt injection); Grok verdicts therefore inform a human
  reviewer, while the deterministic checks — which no string content can
  influence — are the layer to gate CI on.
- **Local only**: no telemetry, no network calls except the optional
  Grok layer, and reports are written only to the path given by `--out`.
