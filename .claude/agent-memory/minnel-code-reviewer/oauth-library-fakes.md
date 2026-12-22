---
name: oauth-library-fakes
description: Sign-in error paths in load_credentials - tests fake the whole flow, so probe the real oauthlib/google-auth offline before trusting a claim about refused scopes
metadata:
  type: project
---

Found 2026-12-22 reviewing 88099ac..3115e2b (google-auth 2.62.0, google-auth-oauthlib 1.5.0,
oauthlib 4.0.1); check again when those versions or `load_credentials` change.

- `test_ungranted_scope_is_an_error` fakes `has_scopes()` as False. The real one compares with the
  scopes *requested*, not `granted_scopes`, so the "Google did not grant" branch wasn't reachable.
- A reply without the scope raises oauthlib's `Warning("Scope has changed ...")`; a refused
  consent raises `AccessDeniedError`. Neither is a `GmailError`, so callers don't catch it.
- A refresh that comes back without a requested scope only logs a warning.

**How to apply:** for a claim about what Google's libraries do, run the real flow offline with
`oauth2session.send` replaced by a made-up reply, and read the installed source.
