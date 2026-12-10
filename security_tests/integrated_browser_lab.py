import base64
import json
import secrets
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import threading

from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

from passkey_challenge import ChallengeStore
from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions


LAB_PYTHON = sys.argv[1]
VERIFIER = sys.argv[2]

USER = "synthetic-browser-user"
BINDING = secrets.token_urlsafe(32)


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def decode(value):
    return base64.urlsafe_b64decode(
        value + "=" * (-len(value) % 4)
    )


class TestPage(BaseHTTPRequestHandler):

    def do_GET(self):

        if self.path != "/":
            self.send_error(404)
            return

        body = b"""<!doctype html>
        <html>
        <head><title>KurdWay Passkey Lab</title></head>
        <body><h1>Isolated KurdWay Security Lab</h1></body>
        </html>"""

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def verify(data, reject=False):

    result = subprocess.run(
        [LAB_PYTHON, VERIFIER],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        timeout=30
    )

    if reject:
        assert result.returncode != 0
        assert "InvalidAuthenticationResponse" in result.stderr
        return

    if result.returncode:
        raise RuntimeError(result.stderr)

    return json.loads(result.stdout)


CREATE = """
async ({challenge, userId}) => {

    const convert = value => Uint8Array.from(
        atob(value.replace(/-/g, '+').replace(/_/g, '/')
        + '='.repeat((4 - value.length % 4) % 4)),
        c => c.charCodeAt(0)
    );

    const encode = buffer => btoa(
        String.fromCharCode(...new Uint8Array(buffer))
    ).replace(/\\+/g, '-')
     .replace(/\\//g, '_')
     .replace(/=+$/, '');

    const credential = await navigator.credentials.create({
        publicKey: {
            challenge: convert(challenge),
            rp: {id: 'localhost', name: 'KurdWay Lab'},
            user: {
                id: convert(userId),
                name: 'browser@example.com',
                displayName: 'KurdWay Test'
            },
            pubKeyCredParams: [
                {type: 'public-key', alg: -7}
            ],
            authenticatorSelection: {
                residentKey: 'required',
                userVerification: 'required'
            },
            attestation: 'none',
            timeout: 15000
        }
    });

    return {
        id: credential.id,
        rawId: encode(credential.rawId),
        type: credential.type,
        response: {
            clientDataJSON: encode(
                credential.response.clientDataJSON
            ),
            attestationObject: encode(
                credential.response.attestationObject
            )
        }
    };
}
"""


GET = """
async ({challenge, credentialId}) => {

    const convert = value => Uint8Array.from(
        atob(value.replace(/-/g, '+').replace(/_/g, '/')
        + '='.repeat((4 - value.length % 4) % 4)),
        c => c.charCodeAt(0)
    );

    const encode = buffer => btoa(
        String.fromCharCode(...new Uint8Array(buffer))
    ).replace(/\\+/g, '-')
     .replace(/\\//g, '_')
     .replace(/=+$/, '');

    const credential = await navigator.credentials.get({
        publicKey: {
            challenge: convert(challenge),
            rpId: 'localhost',
            userVerification: 'required',
            allowCredentials: [{
                type: 'public-key',
                id: convert(credentialId)
            }],
            timeout: 15000
        }
    });

    return {
        id: credential.id,
        rawId: encode(credential.rawId),
        type: credential.type,
        response: {
            clientDataJSON: encode(
                credential.response.clientDataJSON
            ),
            authenticatorData: encode(
                credential.response.authenticatorData
            ),
            signature: encode(
                credential.response.signature
            ),
            userHandle: credential.response.userHandle
                ? encode(credential.response.userHandle)
                : null
        }
    };
}
"""


server = ThreadingHTTPServer(
    ("127.0.0.1", 0), TestPage
)

origin = f"http://localhost:{server.server_port}"

thread = threading.Thread(
    target=server.serve_forever,
    daemon=True
)

thread.start()

try:

    with tempfile.TemporaryDirectory() as folder:

        database = Path(folder) / "browser-test.sqlite3"

        def connect():

            conn = sqlite3.connect(database, timeout=10)
            conn.execute("PRAGMA foreign_keys=ON")
            return conn

        with closing(connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE users(
                    id INTEGER PRIMARY KEY,
                    role TEXT NOT NULL,
                    blocked INTEGER NOT NULL DEFAULT 0
                )
            """)

            conn.executemany(
                "INSERT INTO users VALUES(?,?,?)",
                [(1, "user", 0), (2, "user", 0)]
            )

        identity = IdentityBridge(connect)
        identity.initialize()

        store = PasskeySessions(connect)
        store.initialize()
        store.initialize_sessions()

        user_handle = identity.ensure_identity(1)
        other_handle = identity.ensure_identity(2)

        print("BROWSER ACCOUNT IDENTITY PASS")

        challenges = ChallengeStore()

        with sync_playwright() as playwright:

            browser = playwright.chromium.launch(
                headless=True
            )

            try:

                context = browser.new_context()
                page = context.new_page()

                page.goto(origin, timeout=15000)

                assert page.evaluate("window.isSecureContext")
                assert page.evaluate(
                    "typeof PublicKeyCredential !== 'undefined'"
                )

                print("BROWSER SECURE CONTEXT PASS")

                cdp = context.new_cdp_session(page)

                cdp.send("WebAuthn.enable")

                authenticator = cdp.send(
                    "WebAuthn.addVirtualAuthenticator",
                    {
                        "options": {
                            "protocol": "ctap2",
                            "transport": "internal",
                            "hasResidentKey": True,
                            "hasUserVerification": True,
                            "isUserVerified": True,
                            "automaticPresenceSimulation": True
                        }
                    }
                )

                print("VIRTUAL AUTHENTICATOR PASS")

                identifier, challenge = challenges.issue(
                    "registration", BINDING
                )


                credential = page.evaluate(CREATE, {
                    "challenge": encode(challenge),
                    "userId": encode(user_handle)
                })

                expected = challenges.consume(
                    identifier, "registration", BINDING
                )

                assert expected == challenge

                registration = verify({
                    "operation": "registration",
                    "credential": credential,
                    "challenge": encode(expected),
                    "origin": origin
                })

                credential_id = decode(
                    registration["credential_id"]
                )

                store.register_verified(
                    user_handle,
                    credential_id,
                    decode(registration["public_key"]),
                    registration["sign_count"],
                    registration["backup_eligible"],
                    registration["backed_up"]
                )

                assert identity.resolve_identity(user_handle) == 1

                print("BROWSER PASSKEY REGISTRATION PASS")
                print("SERVER REGISTRATION VERIFICATION PASS")
                print("VERIFIED CREDENTIAL STORAGE PASS")

                assert challenges.consume(
                    identifier, "registration", BINDING
                ) is None

                print("REGISTRATION REPLAY REJECTED")

                identifier, challenge = challenges.issue(
                    "authentication", BINDING
                )

                assertion = page.evaluate(GET, {
                    "challenge": encode(challenge),
                    "credentialId": registration["credential_id"]
                })

                expected = challenges.consume(
                    identifier, "authentication", BINDING
                )

                assert expected == challenge
                assert decode(assertion["rawId"]) == credential_id

                saved = store.get_active(user_handle, credential_id)

                assert saved is not None

                request = {
                    "operation": "authentication",
                    "credential": assertion,
                    "challenge": encode(expected),
                    "origin": origin,
                    "public_key": encode(saved["public_key"]),
                    "sign_count": saved["sign_count"]
                }

                result = verify(request)

                assert decode(
                    result["credential_id"]
                ) == credential_id

                assert assertion["id"] == encode(credential_id)

                assert decode(
                    assertion["response"]["userHandle"]
                ) == user_handle

                client = json.loads(decode(
                    assertion["response"]["clientDataJSON"]
                ))

                assert client.get("crossOrigin", False) is False

                session_token = store.issue_verified(
                    user_handle,
                    credential_id,
                    saved["sign_count"],
                    result["sign_count"],
                    result["backup_eligible"],
                    result["backed_up"]
                )

                assert store.resolve_session(session_token) == 1

                print("BROWSER VERIFIED SESSION PASS")

                print("BROWSER AUTHENTICATION PASS")
                print("SERVER SIGNATURE VERIFICATION PASS")
                print("SIGNATURE COUNTER UPDATE PASS")

                verify({
                    **request,
                    "origin": "https://invalid.example"
                }, reject=True)

                print("WRONG ORIGIN REJECTED")

                verify({
                    **request,
                    "challenge": encode(secrets.token_bytes(32))
                }, reject=True)

                print("WRONG CHALLENGE REJECTED")

                assert challenges.consume(
                    identifier, "authentication", BINDING
                ) is None

                print("AUTHENTICATION REPLAY REJECTED")

                assert store.get_active(other_handle, credential_id) is None

                print("CROSS-ACCOUNT ACCESS REJECTED")


                cdp.send(
                    "WebAuthn.setUserVerified",
                    {
                        "authenticatorId":
                            authenticator["authenticatorId"],
                        "isUserVerified": False
                    }
                )

                identifier, challenge = challenges.issue(
                    "authentication", BINDING
                )

                unverified_get = GET.replace(
                    "userVerification: 'required'",
                    "userVerification: 'discouraged'"
                )

                unverified = page.evaluate(
                    unverified_get,
                    {
                        "challenge": encode(challenge),
                        "credentialId":
                            registration["credential_id"]
                    }
                )

                expected = challenges.consume(
                    identifier, "authentication", BINDING
                )

                assert expected == challenge

                saved = store.get_active(user_handle, credential_id)

                assert saved is not None

                auth_data = decode(
                    unverified["response"]["authenticatorData"]
                )

                assert not (auth_data[32] & 0x04)

                verify({
                    "operation": "authentication",
                    "credential": unverified,
                    "challenge": encode(expected),
                    "origin": origin,
                    "public_key": encode(saved["public_key"]),
                    "sign_count": saved["sign_count"]
                }, reject=True)

                print("MISSING USER VERIFICATION REJECTED")

                cdp.send(
                    "WebAuthn.setUserVerified",
                    {
                        "authenticatorId":
                            authenticator["authenticatorId"],
                        "isUserVerified": True
                    }
                )

                assert store.resolve_session(session_token) == 1

                with closing(connect()) as conn, conn:

                    conn.execute(
                        "UPDATE users SET blocked=1 WHERE id=1"
                    )

                    conn.execute(
                        "UPDATE users SET blocked=0 WHERE id=1"
                    )

                assert store.resolve_session(session_token) is None

                print("BROWSER SESSION PERMANENT REVOCATION PASS")

                identifier, challenge = challenges.issue(
                    "authentication", BINDING
                )

                assertion = page.evaluate(GET, {
                    "challenge": encode(challenge),
                    "credentialId": registration["credential_id"]
                })

                expected = challenges.consume(
                    identifier, "authentication", BINDING
                )

                assert expected == challenge

                assert assertion["id"] == encode(credential_id)
                assert assertion["rawId"] == encode(credential_id)

                assert decode(
                    assertion["response"]["userHandle"]
                ) == user_handle

                client = json.loads(decode(
                    assertion["response"]["clientDataJSON"]
                ))

                assert client.get("crossOrigin", False) is False

                saved = store.get_active(
                    user_handle, credential_id
                )

                result = verify({
                    "operation": "authentication",
                    "credential": assertion,
                    "challenge": encode(expected),
                    "origin": origin,
                    "public_key": encode(saved["public_key"]),
                    "sign_count": saved["sign_count"]
                })

                assert decode(result["credential_id"]) == credential_id

                replacement = store.issue_verified(
                    user_handle,
                    credential_id,
                    saved["sign_count"],
                    result["sign_count"],
                    result["backup_eligible"],
                    result["backed_up"]
                )

                assert store.resolve_session(replacement) == 1
                assert store.resolve_session(session_token) is None

                print("BROWSER FRESH AUTHENTICATION PASS")

                assert store.revoke(user_handle, credential_id)

                assert store.resolve_session(replacement) is None

                with closing(connect()) as conn:

                    assert conn.execute(
                        "SELECT COUNT(*) FROM passkey_sessions"
                    ).fetchone()[0] == 0

                    assert conn.execute(
                        "PRAGMA foreign_key_check"
                    ).fetchall() == []

                    assert conn.execute(
                        "PRAGMA quick_check"
                    ).fetchone()[0] == "ok"

                print("BROWSER CREDENTIAL SESSION REVOCATION PASS")
                print("BROWSER DATABASE INTEGRITY PASS")
                assert store.get_active(user_handle, credential_id) is None

                print("REVOKED CREDENTIAL REJECTED")

                cdp.send(
                    "WebAuthn.removeVirtualAuthenticator",
                    {
                        "authenticatorId":
                            authenticator["authenticatorId"]
                    }
                )

                context.close()

            finally:
                browser.close()

finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)

print("KURDWAY BROWSER PASSKEY LAB COMPLETE")
