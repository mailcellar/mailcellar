---
name: oauth-library-fakes
description: Sign-in error paths in gmailapi.sign_in/load_credentials - what the real oauthlib/google-auth raise, the scope and token traps, and how to probe them offline
metadata:
  type: project
---

Checked 2026-12-22 to 2026-12-26 with google-auth 2.62.0, google-auth-oauthlib 1.5.0 and oauthlib
4.0.1; check again when those versions, `sign_in` or `load_credentials` change.

What the libraries do:

- `has_scopes()` compares with the scopes *requested*, not `granted_scopes`; a test that faked it as
  False hid an unreachable branch until 7717115.
- A reply with another scope raises oauthlib's `Warning("Scope has changed ...")`, unless
  `OAUTHLIB_RELAX_TOKEN_SCOPE` is set. An empty `scope` raises nothing (`granted_scopes` is `""`). A
  refused consent raises `AccessDeniedError`.
- A bad `client_secrets.json` raises `ValueError`, `TypeError`, `AttributeError` or a late `KeyError`
  (`client_secret`). A "web" client is accepted; only `setup` refuses it, on purpose.
- `from_authorized_user_file` raises `ValueError` or `AttributeError` for a damaged token file.
- `run_local_server` raises `webbrowser.Error` when the machine has no browser, and
  `WSGITimeoutError`, an `AttributeError`, when a connection closes without a request.
- A refresh that comes back without a requested scope only logs a warning in google-auth.

What mailcellar must keep:

- A read-only token file never holds a wider token.
- A token file that can't be opened (`OSError`) is an error, not a new sign-in: the token may be fine.
- **`effective_scope` swaps readonly for modify when only `token-modify.json` exists.** A new sign-in
  and any command a message suggests must use the scope asked for: `auth --scope modify --renew` does
  nothing unless `keep_modify_token` is set. For any new way to reject a token, probe a folder that
  holds only `token-modify.json`, run the suggested command, and check every caller of
  `renew_command`.

**How to apply:** use the `google` fixture in `tests/test_auth.py` (`redirect`, `reply`). It replaces
`run_local_server`, so it hides that function's own errors: for no browser, run the real one with
`webbrowser._tryorder` set to `[]`. To check the fixture against the real `run_local_server`, replace
`webbrowser.get` with an object whose `open()` requests the redirect address from a thread, and
`requests.Session.send` with a made-up reply. Request `127.0.0.1`, not the `localhost` in the address:
the library holds `::1` without listening, and on macOS a client that tries it first waits for a
timeout, so the probe looks like a hung sign-in.
