import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {performance} from "node:perf_hooks";

import {DynamicMapLoader} from "./atlas-map-loader.mjs";

const origin = process.env.KW_AUDIT_ORIGIN;
const secret = process.env.KW_AUDIT_SECRET;

assert.match(
    origin ?? "",
    /^http:\/\/127\.0\.0\.1:[0-9]{1,5}$/
);

assert.ok(secret && secret.length >= 43);

const endpoint = origin + "/api/private/atlas/viewport";

const fixtures = JSON.parse(
    readFileSync(0, "utf8")
);

let requests = 0;
let transferred = 0;

async function requestPage(params, signal) {

    const query = new URLSearchParams();

    for (const [key, value] of Object.entries(params)) {
        if (value !== null) {
            query.set(key, String(value));
        }
    }

    const response = await fetch(
        endpoint + "?" + query,
        {
            method: "GET",
            headers: {
                "x-kurdway-private-token": secret
            },
            cache: "no-store",
            credentials: "omit",
            redirect: "error",
            signal: AbortSignal.any([
                signal,
                AbortSignal.timeout(10000)
            ])
        }
    );

    assert.equal(response.status, 200);

    assert.match(
        response.headers.get("cache-control") ?? "",
        /no-store/
    );

    assert.match(
        response.headers.get("content-type") ?? "",
        /^application\/json/
    );

    const body = await response.text();

    const bytes = Buffer.byteLength(body);

    assert.ok(bytes <= 2 * 1024 * 1024);

    requests++;
    transferred += bytes;

    return JSON.parse(body);
}

const loader = new DynamicMapLoader(requestPage);

const results = [];

for (const fixture of fixtures) {

    const reference = fixture.identities;

    for (const locale of ["en", "ckb", "kmr"]) {

        const request = {
            ...fixture.request,
            locale
        };

        const before = requests;
        const bytesBefore = transferred;
        const started = performance.now();

        const result = await loader.load(request);

        const elapsed = performance.now() - started;

        assert.ok(result);

        assert.equal(result.state, "ready");

        assert.equal(result.complete, true);

        assert.equal(result.locale, locale);

        assert.equal(
            result.direction,
            locale === "ckb" ? "rtl" : "ltr"
        );

        const identities = result.features.map(
            feature => feature.id
        );

        assert.deepEqual(identities, reference);
        assert.deepEqual(result.features.map(f => f.geometry.coordinates), fixture.coordinates);

        assert.equal(
            new Set(identities).size,
            identities.length
        );

        assert.ok(
            result.features.every(
                feature =>
                    feature.properties.display_label &&
                    feature.properties.navigation_verified === false &&
                    feature.properties.public_release_approved === false
            )
        );

        const row = {
            area: fixture.area,
            locale,
            features: identities.length,
            http_pages: requests - before,
            payload_bytes: transferred - bytesBefore,
            elapsed_ms: Number(elapsed.toFixed(3)),
            complete: true,
            identity_parity: true
        };

        results.push(row);

        console.log(JSON.stringify(row));
    }
}

const first = fixtures[0].request;

const beforeDeferred = requests;

const deferred = await loader.load({
    ...first,
    zoom: 7
});

assert.equal(deferred.state, "zoom_in_required");
assert.equal(requests, beforeDeferred);

// Test actual concurrent HTTP loads.
// An old Sorani request must not override Kurmanji.

const previous = loader.load({
    ...first,
    locale: "ckb"
});

const latest = loader.load({
    ...first,
    locale: "kmr"
});

assert.equal(await previous, null);

const current = await latest;

assert.equal(current.locale, "kmr");
assert.equal(current.complete, true);

assert.deepEqual(
    current.features.map(feature => feature.id),
    fixtures[0].identities
);

// Verify access control over the real HTTP connection.

const query = new URLSearchParams(first);

const unauthorized = await fetch(
    endpoint + "?" + query,
    {
        redirect: "error",
        signal: AbortSignal.timeout(5000)
    }
);

assert.equal(unauthorized.status, 403);

const wrongToken = await fetch(
    endpoint + "?" + query,
    {
        headers: {
            "x-kurdway-private-token": "invalid"
        },
        redirect: "error",
        signal: AbortSignal.timeout(5000)
    }
);

assert.equal(wrongToken.status, 403);

const report = {
    stage: "V19.8E.2B",
    transport: "real_loopback_http",
    areas: fixtures.length,
    identity_deliveries: results.reduce((sum, row) => sum + row.features, 0),
    language_area_combinations: results.length,
    complete_pages_checked: results.reduce(
        (sum, row) => sum + row.http_pages,
        0
    ),
    duplicate_identities: 0,
    identity_parity: true,
    stale_request_protection: true,
    low_zoom_request_suppression: true,
    unauthorized_requests_rejected: true,
    public_release_approved: false,
    results
};

console.log(JSON.stringify({
    audit_report: report
}));

console.log("REAL HTTP MAP LOADER: PASS");
