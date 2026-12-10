const test=require("node:test");
const assert=require("node:assert/strict");

const {
    ElevationNavigation
}=require("./elevation-navigation.js");

// Synthetic test data only.
// Never publish as a real hiking route.

const profile={
    source:"QA synthetic elevation profile",
    samples:[
        {distance_m:0,elevation_m:1000},
        {distance_m:500,elevation_m:1200},
        {distance_m:1000,elevation_m:1100},
        {distance_m:1500,elevation_m:1500}
    ]
};

function motor(){
    return new ElevationNavigation(profile);
}

function progress(distance,extra={}){
    return {
        status:"on_route",
        completed_m:distance,
        total_m:1500,
        accuracy_m:8,
        ...extra
    };
}

test("Total ascent",()=>{
    assert.equal(motor().summary().ascent_m,600);
});

test("Total descent",()=>{
    assert.equal(motor().summary().descent_m,100);
});

test("Highest point",()=>{
    assert.equal(motor().summary().highest_m,1500);
});

test("Lowest point",()=>{
    assert.equal(motor().summary().lowest_m,1000);
});

test("Initial elevation",()=>{
    assert.equal(
        motor().update(progress(0)).elevation_m,
        1000
    );
});

test("Interpolated route elevation",()=>{
    assert.equal(
        motor().update(progress(250)).elevation_m,
        1100
    );
});

test("Remaining ascent",()=>{
    assert.equal(
        motor().update(progress(250))
            .remaining_ascent_m,
        500
    );
});

test("Remaining descent",()=>{
    assert.equal(
        motor().update(progress(750))
            .remaining_descent_m,
        50
    );
});

test("Finished route",()=>{
    const r=motor().update(progress(1500));

    assert.equal(r.remaining_ascent_m,0);
    assert.equal(r.remaining_descent_m,0);
    assert.equal(r.progress_percent,100);
});

test("Off-route elevation unavailable",()=>{
    const r=motor().update(progress(500,{
        status:"off_route"
    }));

    assert.equal(r.elevation_m,null);
});

test("Poor GPS elevation unavailable",()=>{
    const r=motor().update(progress(500,{
        accuracy_m:150
    }));

    assert.equal(r.elevation_m,null);
});

test("Negative GPS accuracy rejected",()=>{
    assert.equal(
        motor().update(progress(500,{
            accuracy_m:-1
        })).elevation_m,
        null
    );
});

test("Profile length mismatch rejected",()=>{
    const r=motor().update(progress(500,{
        total_m:900
    }));

    assert.equal(r.status,"profile_length_mismatch");
});

test("Negative progress rejected",()=>{
    assert.equal(
        motor().update(progress(-100)).elevation_m,
        null
    );
});

test("Progress outside route rejected",()=>{
    assert.equal(
        motor().update(progress(1600)).elevation_m,
        null
    );
});

test("Missing source rejected",()=>{
    assert.throws(()=>new ElevationNavigation({
        samples:profile.samples
    }));
});

test("Missing elevation rejected",()=>{
    assert.throws(()=>new ElevationNavigation({
        source:"QA",
        samples:[
            {distance_m:0,elevation_m:1000},
            {distance_m:500,elevation_m:null}
        ]
    }));
});

test("Unordered samples rejected",()=>{
    assert.throws(()=>new ElevationNavigation({
        source:"QA",
        samples:[
            {distance_m:500,elevation_m:1000},
            {distance_m:100,elevation_m:1200}
        ]
    }));
});

test("Duplicate distance rejected",()=>{
    assert.throws(()=>new ElevationNavigation({
        source:"QA",
        samples:[
            {distance_m:0,elevation_m:1000},
            {distance_m:0,elevation_m:1200}
        ]
    }));
});

test("Invalid elevation rejected",()=>{
    assert.throws(()=>new ElevationNavigation({
        source:"QA",
        samples:[
            {distance_m:0,elevation_m:1000},
            {distance_m:500,elevation_m:99999}
        ]
    }));
});

test("Source attribution preserved",()=>{
    const r=motor().update(progress(500));

    assert.equal(r.source,profile.source);
    assert.equal(
        r.elevation_type,
        "route_profile_estimate"
    );
});

test("Profile remains independent of input",()=>{
    const input=JSON.parse(JSON.stringify(profile));
    const n=new ElevationNavigation(input);

    input.samples[0].elevation_m=5000;

    assert.equal(
        n.update(progress(0)).elevation_m,
        1000
    );
});
