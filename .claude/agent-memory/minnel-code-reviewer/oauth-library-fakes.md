---
name: oauth-library-fakes
description: Sign-in error paths in gmailapi.sign_in/load_credentials - what the real oauthlib/google-auth raise, which are caught, and how to probe them offline
metadata:
  type: project
---

Checked 2026-12-22 at cefe856 (google-auth 2.62.0, google-auth-oauthlib 1.5.0, oauthlib 4.0.1);
check again when those versions, `sign_in` or `load_credentials` change.

- `has_scopes()` compares with the scopes *requested*, not `granted_scopes`. A test that faked it
  as False hid an unreachable branch until deacbf6; `lacks_scope()` replaced it.
- A reply with another scope raises oauthlib's `Warning("Scope has changed ...")`; an empty
  `scope` raises nothing (`granted_scopes` is `""`); a refused consent raises `AccessDeniedError`.
- Since 2026-12-23 `sign_in` turns every `OAuth2Error` into a `GmailError`, and the `Warning` when the
  scope is granted along with another too: a readonly token file must not hold a wider token.
- Also since then, `requests.RequestException` while the code is exchanged for a token is a
  `GmailError`, and `read_client` checks `client_secrets.json` first: the library raises `ValueError`,
  `TypeError`, `AttributeError` or a late `KeyError` (`client_secret`) for a bad one. A "web" client
  passes on purpose, because the library takes it; `setup` refuses it.
- Also since then, a damaged token file (`from_authorized_user_file` raises `ValueError` or
  `AttributeError`) leads to a new sign-in, or `NeedsConsent` unattended, as a rejected one does. One
  that can't be opened (`OSError`) is a `GmailError` instead: the token may be fine.
- A refresh that comes back without a requested scope only logs a warning in google-auth.

**How to apply:** use the `google` fixture in `tests/test_auth.py` (`redirect`, `reply`). To check
that fixture against the real `run_local_server`, replace `webbrowser.get` with an object whose
`open()` requests the redirect address from a thread, and `requests.Session.send` with a made-up reply.
