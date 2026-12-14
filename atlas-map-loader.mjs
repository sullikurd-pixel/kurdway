// Isolated development map loader.
// No automatic network access.
// No embedded credentials or production activation.

const MAX_PAGE_SIZE = 200;
const MAX_PAGES = 20;
const MAX_FEATURES = MAX_PAGE_SIZE * MAX_PAGES;

const SENSITIVE = new Set([
    "place=isolated_dwelling",
    "historic=archaeological_site",
    "historic=ruins",
    "amenity=police"
]);

const LOCALES = new Set(["en", "ckb", "kmr"]);

export function normalizeLocale(locale) {
    const value = locale === "ku" ? "kmr" : locale;
    if (!LOCALES.has(value)) {
        throw new Error("Invalid locale");
    }
    return value;
}

export function normalizeRequest(input) {
    if (!input || typeof input !== "object") {
        throw new Error("Invalid map request");
    }

    const {west, south, east, north, zoom} = input;

    if (![west, south, east, north, zoom].every(
        Number.isFinite
    )) {
        throw new Error("Invalid bounds");
    }

    if (
        west < -180 || east > 180 ||
        south < -90 || north > 90 ||
        west >= east || south >= north ||
        zoom < 0 || zoom > 24
    ) {
        throw new Error("Invalid map extent");
    }

    const locale = normalizeLocale(
        input.locale ?? "en"
    );

    const country = input.country ?? "all";
    const category = input.category ?? "all";
    const limit = input.limit ?? MAX_PAGE_SIZE;

    if (!["all", "ir", "iq", "tr", "sy"].includes(
        country
    )) {
        throw new Error("Invalid source country");
    }

    if (
        typeof category !== "string" ||
        !/^(all|[a-z_]{1,40}=[a-z_]{1,60})$/.test(
            category
        )
    ) {
        throw new Error("Invalid category");
    }

    if (
        !Number.isInteger(limit) ||
        limit < 1 ||
        limit > MAX_PAGE_SIZE
    ) {
        throw new Error("Invalid page size");
    }

    return Object.freeze({
        west, south, east, north, zoom,
        locale, country, category, limit
    });
}

function deferred(request) {
    return (
        request.zoom < 8 ||
        request.east - request.west > 2 ||
        request.north - request.south > 2
    );
}

function safeLabel(value) {
    return (
        typeof value === "string" &&
        value.trim().length > 0 &&
        value.length <= 512 &&
        !/[\p{Cc}\p{Cs}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u.test(
            value
        )
    );
}

function validateFeature(feature, request) {
    if (
        !feature ||
        feature.type !== "Feature" ||
        typeof feature.id !== "string" ||
        !/^[nwr][1-9][0-9]{0,17}$/.test(feature.id)
    ) {
        throw new Error("Invalid feature identity");
    }

    const props = feature.properties;

    if (
        !props ||
        props.locale !== request.locale ||
        props.navigation_verified !== false ||
        props.public_release_approved !== false ||
        props.name_generated !== false ||
        !safeLabel(props.display_label) ||
        typeof props.category !== "string" ||
        !/^[a-z_]{1,40}=[a-z_]{1,60}$/.test(
            props.category
        ) ||
        SENSITIVE.has(props.category)
    ) {
        throw new Error("Invalid feature properties");
    }

    if (
        request.category !== "all" &&
        props.category !== request.category
    ) {
        throw new Error("Category mismatch");
    }

    if (!["ir", "iq", "tr", "sy"].includes(
        props.source_country
    )) {
        throw new Error("Invalid source country");
    }

    if (
        request.country !== "all" &&
        request.country !== props.source_country
    ) {
        throw new Error("Country mismatch");
    }

    if (
        props.name !== null &&
        !safeLabel(props.name)
    ) {
        throw new Error("Invalid name");
    }

    const geometry = feature.geometry;
    const coordinates = geometry?.coordinates;

    if (
        geometry?.type !== "Point" ||
        !Array.isArray(coordinates) ||
        coordinates.length !== 2 ||
        !coordinates.every(Number.isFinite)
    ) {
        throw new Error("Invalid geometry");
    }

    const [lon, lat] = coordinates;

    if (
        lon < request.west ||
        lon > request.east ||
        lat < request.south ||
        lat > request.north
    ) {
        throw new Error("Feature outside viewport");
    }

    // Explicit allowlist for the renderer.
    return {
        type: "Feature",
        id: feature.id,
        geometry: {
            type: "Point",
            coordinates: [lon, lat]
        },
        properties: {
            name: props.name,
            category_label: safeLabel(props.category_label) ? props.category_label : props.category,
            ckb: safeLabel(props.ckb) ? props.ckb : null,
            kmr: safeLabel(props.kmr) ? props.kmr : null,
            sourceFallback: props.name_status === "dialect_review_required",
            display_label: props.display_label,
            category: props.category,
            source_country: props.source_country,
            locale: request.locale,
            direction: request.locale === "ckb"
                ? "rtl" : "ltr",
            translation_status: "draft",
            name_generated: false,
            navigation_verified: false,
            public_release_approved: false
        }
    };
}

function validatePage(page, request) {
    if (
        !page ||
        page.type !== "FeatureCollection" ||
        page.locale !== request.locale ||
        page.state !== "ready" ||
        page.deferred !== false ||
        page.private_preview !== true ||
        page.public_release_approved !== false ||
        !Array.isArray(page.features) ||
        page.features.length > request.limit ||
        typeof page.more_available !== "boolean"
    ) {
        throw new Error("Invalid map response");
    }

    const cursor = page.next_cursor;

    if (
        cursor !== null &&
        (
            typeof cursor !== "string" ||
            cursor.length > 1024 ||
            !/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(
                cursor
            )
        )
    ) {
        throw new Error("Invalid response cursor");
    }

    if (page.more_available !== (cursor !== null)) {
        throw new Error("Invalid pagination state");
    }
}

function collection(features, request, state, complete) {
    return {
        type: "FeatureCollection",
        features,
        state,
        complete,
        locale: request.locale,
        direction: request.locale === "ckb"
            ? "rtl" : "ltr",
        attribution: "© OpenStreetMap contributors",
        license: "ODbL-1.0",
        public_release_approved: false,
        navigation_verified: false
    };
}

export class DynamicMapLoader {
    #requestPage;
    #controller = null;
    #generation = 0;

    constructor(requestPage) {
        if (typeof requestPage !== "function") {
            throw new Error("Transport required");
        }
        this.#requestPage = requestPage;
    }

    cancel() {
        this.#generation++;
        this.#controller?.abort();
        this.#controller = null;
    }

    async load(input) {
        this.cancel();

        const request = normalizeRequest(input);
        const generation = this.#generation;

        if (deferred(request)) {
            return collection(
                [], request, "zoom_in_required", false
            );
        }

        const controller = new AbortController();
        this.#controller = controller;

        const records = new Map();
        const cursors = new Set();

        let cursor = null;

        const stale = () =>
            controller.signal.aborted ||
            generation !== this.#generation;

        try {
            for (let i = 0; i < MAX_PAGES; i++) {
                if (stale()) return null;

                const page = await this.#requestPage(
                    {...request, cursor},
                    controller.signal
                );

                if (stale()) return null;

                validatePage(page, request);

                for (const raw of page.features) {
                    const feature = validateFeature(
                        raw, request
                    );

                    if (records.has(feature.id)) {
                        const previous = records.get(
                            feature.id
                        );

                        if (
                            JSON.stringify(previous) !==
                            JSON.stringify(feature)
                        ) {
                            throw new Error(
                                "Conflicting duplicate identity"
                            );
                        }
                    } else {
                        records.set(feature.id, feature);
                    }
                }

                if (records.size > MAX_FEATURES) {
                    throw new Error("Feature budget exceeded");
                }

                if (page.next_cursor === null) {
                    return collection(
                        Array.from(records.values()),
                        request, "ready", true
                    );
                }

                if (cursors.has(page.next_cursor)) {
                    throw new Error("Repeated cursor");
                }

                cursors.add(page.next_cursor);
                cursor = page.next_cursor;
            }

            // Never present a partial result as complete.
            return collection(
                Array.from(records.values()),
                request, "detail_limit_reached", false
            );

        } catch (error) {
            if (stale()) return null;
            throw error;

        } finally {
            if (generation === this.#generation) {
                this.#controller = null;
            }
        }
    }
}
