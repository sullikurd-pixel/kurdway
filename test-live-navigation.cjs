const test=require("node:test");
const assert=require("node:assert/strict");

const {
    LiveNavigation
}=require("./live-navigation.js");

const geometry={
    type:"LineString",
    coordinates:[
        [10,60],
        [10,60.005],
        [10,60.01]
    ]
};

let time=Date.now();

function update(n,lon,lat,accuracy=5){

    time+=2000;

    return n.update({
        longitude:lon,
        latitude:lat,
        accuracy,
        time
    },time);
}

test("Route distance",()=>{
    const n=new LiveNavigation(geometry);
    assert.ok(n.total>1100&&n.total<1120);
});

test("Start remaining distance",()=>{
    const n=new LiveNavigation(geometry);
    const r=update(n,10,60);
    assert.equal(r.status,"on_route");
    assert.equal(r.remaining_m,Math.round(n.total));
});

test("Halfway progress",()=>{
    const n=new LiveNavigation(geometry);
    const r=update(n,10,60.005);
    assert.equal(r.progress_percent,50);
});

test("Endpoint distance",()=>{
    const n=new LiveNavigation(geometry);
    const r=update(n,10,60.01);
    assert.equal(r.remaining_m,0);
});

test("Poor GPS accuracy",()=>{
    const n=new LiveNavigation(geometry);
    assert.equal(
        update(n,10,60,100).status,
        "gps_unreliable"
    );
});

test("Stale GPS",()=>{
    const n=new LiveNavigation(geometry);
    const r=n.update({
        longitude:10,
        latitude:60,
        accuracy:5,
        time:Date.now()-60000
    });
    assert.equal(r.status,"gps_unreliable");
});

test("Duplicate timestamp",()=>{
    const n=new LiveNavigation(geometry);
    const f={
        longitude:10,
        latitude:60,
        accuracy:5,
        time:Date.now()
    };
    n.update(f,f.time);
    assert.equal(
        n.update(f,f.time).status,
        "duplicate_fix"
    );
});

test("Deviation confirmation",()=>{
    const n=new LiveNavigation(geometry);
    assert.equal(
        update(n,10.02,60).status,
        "possible_deviation"
    );
    update(n,10.02,60);
    assert.equal(
        update(n,10.02,60).status,
        "off_route"
    );
});

test("Return to route",()=>{
    const n=new LiveNavigation(geometry);
    for(let i=0;i<3;i++)
        update(n,10.02,60);

    assert.equal(
        update(n,10,60).status,
        "on_route"
    );
});

test("No distance when off route",()=>{
    const n=new LiveNavigation(geometry);
    assert.equal(
        update(n,10.02,60).remaining_m,
        null
    );
});

test("Invalid geometry rejected",()=>{
    assert.throws(()=>new LiveNavigation({
        type:"LineString",
        coordinates:[[10,60],[999,999]]
    }));
});

test("Zero length rejected",()=>{
    assert.throws(()=>new LiveNavigation({
        type:"LineString",
        coordinates:[[10,60],[10,60]]
    }));
});

test("Disconnected geometry rejected",()=>{
    assert.throws(()=>new LiveNavigation({
        type:"MultiLineString",
        coordinates:[
            [[10,60],[10,60.005]],
            [[11,60],[11,60.005]]
        ]
    }));
});

test("Connected multiline accepted",()=>{
    const n=new LiveNavigation({
        type:"MultiLineString",
        coordinates:[
            [[10,60],[10,60.005]],
            [[10,60.005],[10,60.01]]
        ]
    });
    assert.ok(n.total>1100);
});

test("Overlapping route ambiguity",()=>{
    const n=new LiveNavigation({
        type:"LineString",
        coordinates:[
            [10,60],[10,60.01],[10,60]
        ]
    });
    assert.equal(
        update(n,10,60.005).status,
        "ambiguous_position"
    );
});

test("Unexpected progress jump",()=>{
    const n=new LiveNavigation(geometry);
    update(n,10,60);
    assert.equal(
        update(n,10,60.01).status,
        "uncertain_progress"
    );
});

test("Reset navigation",()=>{
    const n=new LiveNavigation(geometry);
    update(n,10,60);
    n.reset();
    assert.equal(
        update(n,10,60.01).remaining_m,
        0
    );
});

test("GPS interruption resets deviation",()=>{
    const n=new LiveNavigation(geometry);
    update(n,10.02,60);
    update(n,10.02,60);
    time+=20000;
    assert.equal(
        update(n,10.02,60).status,
        "possible_deviation"
    );
});

test("route start requires a fresh, accurate GPS fix",()=>{
    const now=100000;
    const coords={longitude:44,latitude:36,accuracy:10};
    const origin=(timestamp,changes={})=>LiveNavigation.routeOrigin({timestamp,coords:{...coords,...changes}},now);
    assert.deepEqual(origin(now),{lat:36,lon:44});
    for(const timestamp of [now-10001,now+1,NaN,undefined])assert.equal(origin(timestamp),null);
    for(const accuracy of [NaN,Infinity,-1,101,undefined])assert.equal(origin(now,{accuracy}),null);
    assert.equal(origin(now,{longitude:181}),null);
    assert.equal(LiveNavigation.routeOrigin(null),null);
});
