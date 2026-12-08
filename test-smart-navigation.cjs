const test=require("node:test");
const assert=require("node:assert/strict");

const {SmartNavigation}=require("./smart-navigation.js");

const trip={
    navigation_allowed:true,
    trailhead:[10,60],
    summit:[10.01,60.01]
};

let time=Date.now();

function fix(point,accuracy=5){
    time+=2000;
    return {
        longitude:point[0],
        latitude:point[1],
        accuracy,
        time
    };
}

function update(nav,point,accuracy=5){
    const p=fix(point,accuracy);
    return nav.update(p,p.time);
}

function arrive(nav,point){
    for(let i=0;i<3;i++)update(nav,point);
}

test("Initial access phase",()=>{
    assert.equal(new SmartNavigation(trip).phase,"access");
});

test("Access to ascent",()=>{
    const n=new SmartNavigation(trip);
    arrive(n,trip.trailhead);
    assert.equal(n.phase,"ascent");
});

test("Ascent to return",()=>{
    const n=new SmartNavigation(trip);
    arrive(n,trip.trailhead);
    arrive(n,trip.summit);
    assert.equal(n.phase,"return");
});

test("Complete mountain trip",()=>{
    const n=new SmartNavigation(trip);
    arrive(n,trip.trailhead);
    arrive(n,trip.summit);
    arrive(n,trip.trailhead);
    assert.equal(n.phase,"complete");
});

test("Single GPS fix cannot advance phase",()=>{
    const n=new SmartNavigation(trip);
    update(n,trip.trailhead);
    assert.equal(n.phase,"access");
});

test("Poor GPS accuracy rejected",()=>{
    const n=new SmartNavigation(trip);
    for(let i=0;i<3;i++)
        update(n,trip.trailhead,100);
    assert.equal(n.phase,"access");
});

test("Stale GPS rejected",()=>{
    const n=new SmartNavigation(trip);
    const p=fix(trip.trailhead);
    n.update(p,p.time+60000);
    assert.equal(n.count,0);
});

test("Duplicate timestamp rejected",()=>{
    const n=new SmartNavigation(trip);
    const p=fix(trip.trailhead);
    for(let i=0;i<3;i++)n.update(p,p.time);
    assert.equal(n.phase,"access");
});

test("Pause prevents transition",()=>{
    const n=new SmartNavigation(trip);
    n.pause();
    arrive(n,trip.trailhead);
    assert.equal(n.phase,"access");
});

test("Resume permits transition",()=>{
    const n=new SmartNavigation(trip);
    n.pause();
    n.resume();
    arrive(n,trip.trailhead);
    assert.equal(n.phase,"ascent");
});

test("Stop prevents restart",()=>{
    const n=new SmartNavigation(trip);
    n.stop();
    n.resume();
    arrive(n,trip.trailhead);
    assert.equal(n.phase,"access");
});

test("Unreviewed trip rejected",()=>{
    assert.throws(()=>new SmartNavigation({
        ...trip,navigation_allowed:false
    }));
});

test("Invalid summit rejected",()=>{
    assert.throws(()=>new SmartNavigation({
        ...trip,summit:[999,999]
    }));
});

test("Cannot skip trailhead",()=>{
    const n=new SmartNavigation(trip);
    arrive(n,trip.summit);
    assert.equal(n.phase,"access");
});

test("Leaving target resets confirmations",()=>{
    const n=new SmartNavigation(trip);
    update(n,trip.trailhead);
    update(n,trip.trailhead);
    update(n,[10.02,60.02]);
    update(n,trip.trailhead);
    assert.equal(n.phase,"access");
});

test("GPS interruption resets confirmations",()=>{
    const n=new SmartNavigation(trip);
    update(n,trip.trailhead);
    update(n,trip.trailhead);
    time+=20000;
    update(n,trip.trailhead);
    assert.equal(n.phase,"access");
    assert.equal(n.count,1);
});
