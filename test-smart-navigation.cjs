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

const {Expedition}=require('./smart-navigation.js');
const reviewed={...trip,id:'synthetic',revision:'a'.repeat(64),stages:{}};
for(const stage of ['ascent','return']){
    reviewed.stages[stage]={stage,navigation_allowed:true,coverage:'reviewed_line'};
}

test('Reviewed stage waits for confirmation and rejects mismatched or cancelled returns',async t=>{
    const nav=new Expedition(reviewed,'iq',5);
    nav.active={stage:'ascent'};
    nav.phase='ascent';
    const now=Date.now();
    const fix={longitude:trip.summit[0],latitude:trip.summit[1],accuracy:5,time:now};
    for(let i=2;i>=0;i--)nav.update({...fix,time:now-i*1500},now);
    assert.equal(nav.phase,'ascent');
    assert.equal(nav.pending,'return');
    const data={...reviewed.stages.return,revision:reviewed.revision,validation:'reviewed_match',
        geometry:{type:'LineString',coordinates:[trip.summit,trip.trailhead]},duration_s:200,distance_m:1200};
    t.mock.method(globalThis,'fetch',async(url,params)=>{
        const body=JSON.parse(params.body);
        assert.equal(body.stage,'return');
        assert.equal(body.fix.lon,trip.summit[0]);
        assert.equal(params.cache,'no-store');
        return {ok:true,json:async()=>({...data})};
    });
    assert.equal((await nav.calculate(nav.arrival)).stage,'return');
    data.navigation_allowed=false;
    await assert.rejects(nav.calculate(nav.arrival),/match/);
    data.navigation_allowed=true;
    data.revision='b'.repeat(64);
    await assert.rejects(nav.calculate(nav.arrival),/match/);
    data.revision=reviewed.revision;
    const pending=nav.calculate(nav.arrival);
    nav.pause();
    await assert.rejects(pending);
    assert.equal(nav.pending,null);
    assert.equal(nav.phase,'ascent');
});

test('Expedition needs reviewed stages, valid fix and independent access',async()=>{
    assert.throws(()=>new Expedition(trip,'iq',5));
    const nav=new Expedition(reviewed,'iq',5);
    await assert.rejects(nav.calculate({longitude:10,latitude:60,time:1,accuracy:5}));
    await assert.rejects(nav.calculate({longitude:10,latitude:60,time:Date.now(),accuracy:30}));
    nav.stop();
    assert.equal(nav.stopped,true);
});
