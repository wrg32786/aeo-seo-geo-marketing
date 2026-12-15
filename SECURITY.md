# Security Policy

## Scope

Security reports are relevant when they involve:

- unsafe URL-fetching or SSRF guidance;
- crawler or WAF rules that expose protected content;
- prompt-injection or hidden-instruction handling;
- secrets, credentials, private observations, or customer data in examples or output contracts;
- instructions that encourage policy circumvention, impersonation, deceptive promotion, or unauthorized access;
- generated patches that weaken authentication, authorization, privacy, or data integrity.

## What the fetcher enforces

Every remote request goes through `scripts/od_fetch.py`, which applies `scripts/od_urlsafety.py`:

- `http` and `https` only, with no credentials in the URL;
- no whitespace, control characters, backslash or percent-encoding in the host part;
- no `localhost`, `.local`, `.internal` or cloud metadata hostnames;
- every address a hostname resolves to must be public. Private, loopback, link-local, carrier-grade NAT, IPv4-mapped IPv6, NAT64, 6to4 and Teredo addresses are refused, as are obfuscated IPv4 forms;
- the connection is made to the address that was checked, so a second DNS answer cannot redirect it;
- every redirect hop is checked the same way, and responses are capped in size, time and redirect count.

Known limits: there is no allowlist for auditing a private or staging host (audit a local build folder instead), the tool does not route through a proxy, and it has no browser. Fetched content is treated as data in every skill and agent prompt, and the HTML report escapes it.

`od.py psi` and `--psi` send the page URL to Google's PageSpeed Insights API. No other command contacts a third party.

## Reporting

Use GitHub private vulnerability reporting for this repository when available.

When private reporting is unavailable, open a minimal issue requesting a private contact channel. Do **not** include exploit details, customer information, credentials, or reproduction secrets in the public issue.

Include:

- affected file or workflow;
- impact;
- minimal reproduction;
- safe remediation suggestion;
- whether active exploitation is suspected.

## Response principles

- Preserve evidence and affected versions.
- Patch the shared root cause.
- Add one deterministic regression check.
- Do not publish sensitive details until users have a reasonable remediation path.
- Never weaken validation, access control, or disclosure merely to improve search or AI visibility.
