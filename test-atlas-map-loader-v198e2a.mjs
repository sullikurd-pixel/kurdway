import test from "node:test";
import assert from "node:assert/strict";

import {
    DynamicMapLoader,
    normalizeRequest,
    normalizeLocale
} from "./atlas-map-loader.mjs";

const request = {
    west: 43.9,
    south: 35.9,
    east: 44.5,
    north: 36.5,
    zoom: 12,
    locale: "ckb"
};

function feature(id, locale = "ckb") {
    return {
        type: "Feature",
        id,
        geometry: {
            type: "Point",
            coordinates: [44, 36]
        },
        properties: {
            name: null,
            display_label: "لووتکە",
            category: "natural=peak",
            source_country: "iq",
            locale,
            name_generated: false,
            navigation_verified: false,
            public_release_approved: false
        }
    };
}

function page(features, cursor = null, locale = "ckb") {
    return {
        type: "FeatureCollection",
        features,
        locale,
        state: "ready",
        deferred: false,
        private_preview: true,
        public_release_approved: false,
        next_cursor: cursor,
        more_available: cursor !== null
    };
}

test("legacy Kurmanji compatibility", () => {
    assert.equal(normalizeLocale("ku"), "kmr");
});

test("Sorani and Kurmanji directions", async () => {
    for (const locale of ["ckb", "kmr"]) {
        const loader = new DynamicMapLoader(
            async () => page([], null, locale)
        );

        const result = await loader.load({
            ...request, locale
        });

        assert.equal(
            result.direction,
            locale === "ckb" ? "rtl" : "ltr"
        );
    }
});

test("complete signed pagination", async () => {
    let calls = 0;

    const loader = new DynamicMapLoader(async params => {
        calls++;

        if (params.cursor === null) {
            return page([feature("n1")], "abc.def");
        }

        assert.equal(params.cursor, "abc.def");

        return page([feature("n2")]);
    });

    const result = await loader.load(request);

    assert.equal(calls, 2);
    assert.equal(result.features.length, 2);
    assert.equal(result.complete, true);
});

test("identical duplicates removed", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([feature("n1"), feature("n1")])
    );

    const result = await loader.load(request);
    assert.equal(result.features.length, 1);
});

test("conflicting duplicate rejected", async () => {
    const changed = feature("n1");
    changed.geometry.coordinates = [44.1, 36];

    const loader = new DynamicMapLoader(async () =>
        page([feature("n1"), changed])
    );

    await assert.rejects(
        loader.load(request),
        /Conflicting duplicate/
    );
});

test("unnamed mountains preserved", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([feature("n1")])
    );

    const result = await loader.load(request);

    assert.equal(
        result.features[0].properties.name,
        null
    );

    assert.equal(
        result.features[0].properties.display_label,
        "لووتکە"
    );
});

test("low zoom does not fetch", async () => {
    const loader = new DynamicMapLoader(async () => {
        throw new Error("Unexpected request");
    });

    const result = await loader.load({
        ...request, zoom: 7
    });

    assert.equal(result.state, "zoom_in_required");
    assert.equal(result.complete, false);
});

test("wide viewport does not fetch", async () => {
    const loader = new DynamicMapLoader(async () => {
        throw new Error("Unexpected request");
    });

    const result = await loader.load({
        ...request, east: 50
    });

    assert.equal(result.state, "zoom_in_required");
});

test("empty intermediate page continues", async () => {
    const loader = new DynamicMapLoader(async params =>
        params.cursor === null
            ? page([], "abc.def")
            : page([feature("n1")])
    );

    const result = await loader.load(request);

    assert.equal(result.features.length, 1);
    assert.equal(result.complete, true);
});

test("repeated cursor rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([], "abc.def")
    );

    await assert.rejects(
        loader.load(request),
        /Repeated cursor/
    );
});

test("page budget clearly marked incomplete", async () => {
    let calls = 0;

    const loader = new DynamicMapLoader(async () => {
        calls++;
        return page(
            [feature("n" + calls)],
            "cursor" + calls + ".signature"
        );
    });

    const result = await loader.load(request);

    assert.equal(calls, 20);
    assert.equal(result.complete, false);
    assert.equal(result.state, "detail_limit_reached");
});

test("stale response never replaces new response", async () => {
    let resolveFirst;
    let firstSignal;

    const loader = new DynamicMapLoader(
        (params, signal) => {
            if (params.locale === "ckb") {
                firstSignal = signal;
                return new Promise(resolve => {
                    resolveFirst = resolve;
                });
            }

            return Promise.resolve(
                page([feature("n2", "kmr")], null, "kmr")
            );
        }
    );

    const first = loader.load(request);

    const second = await loader.load({
        ...request, locale: "kmr"
    });

    assert.equal(firstSignal.aborted, true);
    assert.equal(second.features[0].id, "n2");

    resolveFirst(page([feature("n1")]));

    assert.equal(await first, null);
});

test("explicit cancellation", async () => {
    let resolvePage;

    const loader = new DynamicMapLoader(
        () => new Promise(resolve => {
            resolvePage = resolve;
        })
    );

    const pending = loader.load(request);

    loader.cancel();

    resolvePage(page([feature("n1")]));

    assert.equal(await pending, null);
});

test("transport errors remain visible", async () => {
    const loader = new DynamicMapLoader(async () => {
        throw new Error("Network unavailable");
    });

    await assert.rejects(
        loader.load(request),
        /Network unavailable/
    );
});

for (const changed of [
    {west: NaN},
    {east: Infinity},
    {north: 91},
    {zoom: 25},
    {limit: 201},
    {limit: 0},
    {locale: "unknown"},
    {country: "unknown"},
    {category: "' OR 1=1"}
]) {
    test("invalid request " + Object.keys(changed)[0], () => {
        assert.throws(() => normalizeRequest({
            ...request, ...changed
        }));
    });
}

for (const category of [
    "place=isolated_dwelling",
    "historic=ruins",
    "historic=archaeological_site",
    "amenity=police"
]) {
    test("sensitive category rejected: " + category, async () => {
        const item = feature("n1");
        item.properties.category = category;

        const loader = new DynamicMapLoader(async () =>
            page([item])
        );

        await assert.rejects(loader.load(request));
    });
}

test("out of bounds feature rejected", async () => {
    const item = feature("n1");
    item.geometry.coordinates = [50, 36];

    const loader = new DynamicMapLoader(async () =>
        page([item])
    );

    await assert.rejects(loader.load(request));
});

test("false navigation approval rejected", async () => {
    const item = feature("n1");
    item.properties.navigation_verified = true;

    const loader = new DynamicMapLoader(async () =>
        page([item])
    );

    await assert.rejects(loader.load(request));
});

test("unexpected publication approval rejected", async () => {
    const item = feature("n1");
    item.properties.public_release_approved = true;

    const loader = new DynamicMapLoader(async () =>
        page([item])
    );

    await assert.rejects(loader.load(request));
});

test("unexpected properties not passed to renderer", async () => {
    const item = feature("n1");
    item.properties.private_note = "not for rendering";

    const loader = new DynamicMapLoader(async () =>
        page([item])
    );

    const result = await loader.load(request);

    assert.equal(
        "private_note" in result.features[0].properties,
        false
    );
});

test("wrong language response rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([], null, "kmr")
    );

    await assert.rejects(loader.load(request));
});

test("inconsistent pagination rejected", async () => {
    const invalid = page([]);
    invalid.more_available = true;

    const loader = new DynamicMapLoader(async () =>
        invalid
    );

    await assert.rejects(loader.load(request));
});

test("oversized response rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page(Array.from(
            {length: 201},
            (_, i) => feature("n" + (i + 1))
        ))
    );

    await assert.rejects(loader.load(request));
});

test("malformed cursor rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([], "not-a-signed-cursor")
    );

    await assert.rejects(loader.load(request));
});

test("country filter mismatch rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([feature("n1")])
    );

    await assert.rejects(loader.load({
        ...request, country: "ir"
    }));
});

test("category filter mismatch rejected", async () => {
    const loader = new DynamicMapLoader(async () =>
        page([feature("n1")])
    );

    await assert.rejects(loader.load({
        ...request, category: "place=village"
    }));
});
