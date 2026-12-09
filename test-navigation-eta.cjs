const test=require("node:test");
const assert=require("node:assert/strict");

const {
    NavigationETA
}=require("./navigation-eta.js");

const start=Date.now();

function data(progress,seconds,overrides={}){
    return {
        phase:"ascent",
        status:"on_route",
        completed_m:progress,
        remaining_m:1200-progress,
        accuracy_m:8,
        time:start+seconds*1000,
        ...overrides
    };
}

function update(n,progress,seconds,overrides={}){
    const d=data(progress,seconds,overrides);
    return n.update(d,start+seconds*1000);
}

function collect(n){
    let r;

    for(let i=0;i<=12;i++){
        r=update(n,i*5,i*5);
    }

    return r;
}

test("No instant ETA",()=>{
    const n=new NavigationETA();
    assert.equal(update(n,0,0).remaining_s,null);
});

test("Insufficient observation time",()=>{
    const n=new NavigationETA();
    update(n,0,0);
    assert.equal(update(n,5,5).remaining_s,null);
});

test("Measured walking speed",()=>{
    const n=new NavigationETA();
    const r=collect(n);
    assert.equal(r.status,"estimated");
    assert.equal(r.speed_kmh,3.6);
});

test("Remaining route time",()=>{
    const n=new NavigationETA();
    assert.equal(collect(n).remaining_s,1140);
});

test("Estimated arrival",()=>{
    const n=new NavigationETA();
    const r=collect(n);
    assert.equal(
        r.arrival_at,
        start+1200*1000
    );
});

test("Poor GPS removes estimate",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,65,65,{accuracy_m:150}).remaining_s,
        null
    );
});

test("Off route removes estimate",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,65,65,{status:"off_route"}).remaining_s,
        null
    );
});

test("Pause removes estimate",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,65,65,{paused:true}).remaining_s,
        null
    );
});

test("Stop removes estimate",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,65,65,{stopped:true}).remaining_s,
        null
    );
});

test("New phase requires fresh measurements",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,0,65,{phase:"return"}).remaining_s,
        null
    );
});

test("Stale GPS rejected",()=>{
    const n=new NavigationETA();
    assert.equal(
        n.update(data(0,0),start+60000).remaining_s,
        null
    );
});

test("GPS interruption clears estimate",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,70,120).remaining_s,
        null
    );
});

test("Backward progress rejected",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,30,65).remaining_s,
        null
    );
});

test("Unrealistic movement rejected",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,300,65).remaining_s,
        null
    );
});

test("Stationary user has no ETA",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,60,65).remaining_s,
        null
    );
});

test("Duplicate timestamp rejected",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,60,60).remaining_s,
        null
    );
});

test("Completed trip has no ETA",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,1200,65,{
            phase:"complete"
        }).remaining_s,
        null
    );
});

test("Invalid remaining distance rejected",()=>{
    const n=new NavigationETA();
    collect(n);
    assert.equal(
        update(n,65,65,{
            remaining_m:-100
        }).remaining_s,
        null
    );
});

test("Manual reset clears history",()=>{
    const n=new NavigationETA();
    collect(n);
    n.reset();
    assert.equal(
        update(n,65,65).remaining_s,
        null
    );
});

test("Negative accuracy rejected",()=>{
    const n=new NavigationETA();
    assert.equal(
        update(n,0,0,{accuracy_m:-1}).remaining_s,
        null
    );
});
