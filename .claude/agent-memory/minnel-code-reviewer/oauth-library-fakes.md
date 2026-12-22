---
name: oauth-library-fakes
description: Sign-in error paths in gmailapi.sign_in/load_credentials - what the real oauthlib/google-auth raise, which are still uncaught, and how to probe them offline
metadata:
  type: project
---

Checked 2026-12-22 at cefe856 (google-auth 2.62.0, google-auth-oauthlib 1.5.0, oauthlib 4.0.1);
check again when those versions, `sign_in` or `load_credentials` change.

- `has_scopes()` compares with the scopes *requested*, not `granted_scopes`. A test that faked it
  as False hid an unreachable branch until deacbf6; `lacks_scope()` replaced it.
- A reply with another scope raises oauthlib's `Warning("Scope has changed ...")`; an empty
  `scope` raises nothing (`granted_scopes` is `""`); a refused consent raises `AccessDeniedError`.
- Still uncaught at cefe856: the `Warning` when the scope is granted along with another, and every
  other `OAuth2Error` (`server_error`, `invalid_scope`). None is a `GmailError`, so a run over
  several accounts stops. See whether a later commit caught them.
- A refresh that comes back without a requested scope only logs a warning in google-auth.

**How to apply:** use the `google` fixture in `tests/test_auth.py` (`redirect`, `reply`). To check
that fixture against the real `run_local_server`, replace `webbrowser.get` with an object whose
`open()` requests the redirect address from a thread, and `requests.Session.send` with a made-up reply.
