import {DynamicMapLoader, normalizeLocale} from "./atlas-map-loader.mjs";

const copy = {
    en: ["Atlas", "Move closer", "Loading…", "Incomplete · zoom in", "Retry", "All categories", "Source name", "Category", "Draft · navigation unverified", "Search this view"],
    ckb: ["ئەتڵەس", "نزیک ببەرەوە", "باردەکرێت…", "ناتەواوە · نزیک ببەرەوە", "دووبارە هەوڵ بدەرەوە", "هەموو پۆلەکان", "ناوی سەرچاوە", "پۆل", "ڕەشنووس · ڕێنیشاندان پشتڕاست نەکراوەتەوە", "گەڕان لەم دیمەنەدا"],
    kmr: ["Atlas", "Nêzîk bike", "Tê barkirin…", "Kêm e · nêzîk bike", "Dîsa biceribîne", "Hemû kategorî", "Navê çavkaniyê", "Kategorî", "Reşnivîs · rêberî nehatiye piştrastkirin", "Di vê dîmenê de bigere"]
};

async function requestPage({cursor, ...params}, signal) {
    if (cursor) params.cursor = cursor;
    const response = await fetch("/api/private/atlas/viewport?" + new URLSearchParams(params), {
        signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
        cache: "no-store", credentials: "omit", redirect: "error"
    });
    if (!response.ok) throw new Error("Viewport unavailable");
    return response.json();
}

const source = "kw-atlas";
const empty = () => ({type: "FeatureCollection", features: []});

function layers(map) {
    if (map.getSource(source)) return;
    map.addSource(source, {type: "geojson", data: empty(), cluster: true,
        clusterRadius: 46, clusterMaxZoom: 15, attribution: "© OpenStreetMap contributors · ODbL-1.0"});
    const grouped = ["has", "point_count"];
    const single = ["!", grouped];
    for (const [id, filter, radius, color] of [
        ["groups", grouped, ["step", ["get", "point_count"], 15, 20, 20, 100, 25], "#134f47"],
        ["points", single, 7, "#b94727"]
    ]) {
        map.addLayer({id: source + id, source, type: "circle", filter, paint: {
            "circle-radius": radius, "circle-color": color,
            "circle-stroke-width": 2, "circle-stroke-color": "#fff9ee"
        }});
    }
    const font = map.getStyle().layers.find(l => Array.isArray(l.layout?.["text-font"])
        && l.layout["text-font"].every(v => typeof v === "string"))?.layout["text-font"];
    for (const [id, filter, field, count] of [
        ["counts", grouped, "point_count_abbreviated", true], ["labels", single, "label", false]
    ]) {
        map.addLayer({id: source + id, source, type: "symbol", filter, layout: {
            ...(font ? {"text-font": font} : {}),
            "text-field": ["to-string", ["get", field]], "text-size": 13,
            "text-offset": [0, count ? 0 : 1.45], "text-allow-overlap": count
        }, paint: {"text-color": count ? "#ffffff" : "#16372f", "text-halo-color": "#fff",
            "text-halo-width": count ? 0 : 1.6}});
    }
}

function attach(map) {
    const loader = new DynamicMapLoader(requestPage);
    const language = document.getElementById("language");
    const panel = document.createElement("details");
    panel.id = "atlas-panel";
    panel.className = "maplibregl-ctrl maplibregl-ctrl-group";
    panel.style.cssText = "background:#fffaf0;color:#16372f;padding:9px;max-width:min(65vw,270px);font:600 14px/1.5 system-ui";
    const title = document.createElement("summary");
    title.style.cursor = "pointer";
    title.setAttribute("aria-live", "polite");
    const select = document.createElement("select");
    const input = document.createElement("input");
    input.type = "search";
    input.maxLength = 100;
    const retry = document.createElement("button");
    const note = document.createElement("small");
    for (const el of [input, select, retry]) el.style.cssText = "width:100%;height:40px;color:inherit;background:white;margin-top:5px";
    panel.append(title, input, select, retry, note);
    map.addControl({onAdd: () => panel, onRemove: () => panel.remove()}, "bottom-left");
    const popup = new maplibregl.Popup({maxWidth: "min(80vw,310px)"});
    let timer, revision = 0, renderVersion = 0, data, words, locale;

    function display() {
        popup.remove();
        if (!data) return;
        renderVersion++;
        const query = input.value.trim().normalize().toLocaleLowerCase();
        const features = data.features.filter(({properties: p}) =>
            (!select.value || select.value === p.category) &&
            (!query || [p.label, p.ckb, p.kmr, p.category_label].some(
                text => text?.normalize().toLocaleLowerCase().includes(query))));
        map.getSource(source)?.setData({type: "FeatureCollection", features});
        title.textContent = words[0] + " · " + (data.state === "zoom_in_required" ? words[1] :
            features.length + " / " + data.features.length + (data.complete ? "" : " · " + words[3]));
        panel.dataset.state = data.state;
    }

    function cancel() {
        clearTimeout(timer);
        revision++;
        renderVersion++;
        loader.cancel();
        popup.remove();
        data = null;
        if (panel.dataset.state !== "waiting") map.getSource(source)?.setData(empty());
        panel.dataset.state = "waiting";
        title.textContent = words[2];
    }

    function schedule() {
        locale = normalizeLocale(language.value);
        words = copy[locale];
        panel.dir = locale === "ckb" ? "rtl" : "ltr";
        panel.lang = locale;
        input.placeholder = words[9];
        input.setAttribute("aria-label", words[9]);
        select.setAttribute("aria-label", words[7]);
        retry.textContent = words[4];
        retry.hidden = true;
        note.textContent = words[8];
        cancel();
        if (document.hidden) return;
        const version = revision;
        timer = setTimeout(async () => {
            try {
                layers(map);
                const b = map.getBounds();
                const result = await loader.load({west: b.getWest(), south: b.getSouth(),
                    east: b.getEast(), north: b.getNorth(), zoom: map.getZoom(), locale});
                if (!result || version !== revision) return;
                data = result;
                const categories = new Map();
                for (const {id, properties: p} of data.features) {
                    p.identity = id;
                    categories.set(p.category, p.category_label);
                    p.label = p.name && !p.sourceFallback ? p.name :
                        words[p.name ? 6 : 7] + " · " + p.display_label;
                }
                const previous = select.value;
                select.replaceChildren(new Option(words[5], ""));
                for (const [key, label] of categories) select.add(new Option(label, key));
                if (categories.has(previous)) select.value = previous;
                display();
            } catch {
                if (version !== revision) return;
                panel.dataset.state = "error";
                retry.hidden = false;
                title.textContent = words[0] + " · " + words[4];
            }
        }, 280);
    }

    map.on("click", source + "groups", async ({features: [group]}) => {
        if (!data) return;
        const version = renderVersion;
        try {
            const zoom = await map.getSource(source).getClusterExpansionZoom(group.properties.cluster_id);
            if (version === renderVersion) map.easeTo({center: group.geometry.coordinates, zoom});
        } catch { if (version === renderVersion) schedule(); }
    });
    map.on("click", source + "points", ({features: [point]}) => {
        if (!data) return;
        const record = data.features.find(f => f.id === point.properties.identity);
        if (!record) return;
        const p = record.properties;
        const card = document.createElement("article");
        card.style.cssText = "color:#16372f;line-height:1.55;overflow-wrap:anywhere;max-height:40vh;overflow:auto;padding:6px";
        card.dir = panel.dir;
        card.lang = locale;
        const line = (text, dir = panel.dir, tag = "div") => {
            const row = document.createElement(tag);
            row.dir = dir;
            row.textContent = text;
            card.append(row);
        };
        card.setAttribute("aria-label", p.label);
        line(p.label, "auto", "h3");
        line(p.category_label);
        if (p.ckb) line("سۆرانی · " + p.ckb, "rtl");
        if (p.kmr) line("Kurmancî · " + p.kmr, "ltr");
        line(record.geometry.coordinates.slice().reverse().map(n => n.toFixed(5)).join(", "), "ltr");
        line(words[8]);
        const credit = document.createElement("a");
        credit.href = "https://www.openstreetmap.org/copyright";
        credit.target = "_blank";
        credit.rel = "noopener noreferrer";
        credit.dir = "ltr";
        credit.textContent = data.attribution + " · " + data.license;
        card.append(credit);
        popup.setLngLat(record.geometry.coordinates).setDOMContent(card).addTo(map);
    });
    input.oninput = select.onchange = display;
    retry.onclick = schedule;
    language.addEventListener("change", schedule);
    document.addEventListener("visibilitychange", schedule);
    map.on("movestart", cancel);
    map.on("moveend", schedule);
    map.on("style.load", schedule);
    schedule();
}

if (typeof map !== "undefined" && map) {
    if (map.isStyleLoaded()) attach(map);
    else map.once("load", () => attach(map));
}
