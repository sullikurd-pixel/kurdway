(function(root){
    "use strict";

    function validPoint(p){
        return Array.isArray(p)
            && p.length === 2
            && p.every(Number.isFinite)
            && Math.abs(p[0]) <= 180
            && Math.abs(p[1]) <= 90;
    }

    function distance(a,b){
        const rad = Math.PI / 180;
        const dlat = (b[1]-a[1])*rad;
        const dlon = (b[0]-a[0])*rad;

        const h =
            Math.sin(dlat/2)**2 +
            Math.cos(a[1]*rad) *
            Math.cos(b[1]*rad) *
            Math.sin(dlon/2)**2;

        return 12742000 *
            Math.asin(Math.sqrt(Math.min(1,h)));
    }

    class SmartNavigation {

        constructor(trip){

            if(
                trip?.navigation_allowed !== true ||
                !validPoint(trip.trailhead) ||
                !validPoint(trip.summit) ||
                distance(trip.trailhead,trip.summit)<100
            ){
                throw new Error("Reviewed trip required");
            }

            this.trailhead = trip.trailhead.slice();
            this.summit = trip.summit.slice();

            this.phase = "access";
            this.count = 0;
            this.lastTime = 0;
            this.paused = false;
            this.stopped = false;
        }

        pause(){
            this.paused = true;
            this.count = 0;
        }

        resume(){
            if(!this.stopped){
                this.paused = false;
                this.count = 0;
            }
        }

        stop(){
            this.stopped = true;
            this.count = 0;
        }

        update(fix,now=Date.now()){

            if(
                this.paused ||
                this.stopped ||
                this.phase === "complete"
            ) return this.status();

            if(
                !fix ||
                !validPoint([fix.longitude,fix.latitude]) ||
                !Number.isFinite(fix.accuracy) ||
                fix.accuracy < 0 ||
                fix.accuracy > 20 ||
                !Number.isFinite(fix.time) ||
                fix.time > now ||
                now-fix.time > 10000
            ){
                this.count = 0;
                return this.status();
            }

            if(fix.time<=this.lastTime)
                return this.status();

            if(fix.time-this.lastTime>15000)
                this.count=0;

            if(fix.time-this.lastTime<1000)
                return this.status();

            this.lastTime=fix.time;

            const target = this.phase === "ascent"
                ? this.summit
                : this.trailhead;

            const gap = distance(
                [fix.longitude,fix.latitude],
                target
            );

            if(gap+fix.accuracy<=35){
                this.count++;
            }else{
                this.count=0;
            }

            if(this.count>=3){

                const next={
                    access:"ascent",
                    ascent:"return",
                    return:"complete"
                };

                if(this.requiresConfirmation && next[this.phase]!=="complete"){
                    this.pending=next[this.phase];
                    this.count=3;
                    return this.status();
                }
                this.phase=next[this.phase];
                this.count=0;
            }

            return this.status();
        }

        status(){
            return {
                phase:this.phase,
                paused:this.paused,
                stopped:this.stopped,
                completed:this.phase==="complete",
                confirmations:this.count
            };
        }
    }

    // GPS fixes are sent only to the same-origin, loopback-guarded stage endpoint.
    class Expedition extends SmartNavigation {
        constructor(trip, region, mountainId){
            super(trip);
            if(!/^[a-f0-9]{64}$/.test(trip.revision) || !trip.id ||
               !['iq','ir','tr','sy'].includes(region) || !Number.isSafeInteger(mountainId) ||
               mountainId <= 0 || !['ascent','return'].every(key =>
                   trip.stages?.[key]?.navigation_allowed === true &&
                   trip.stages[key].stage === key && trip.stages[key].coverage === 'reviewed_line')){
                throw Error('Reviewed round trip required');
            }
            this.reference={region,mountain_osm_id:mountainId,trip_id:trip.id,revision:trip.revision};
            this.pending=null;
            this.active=null;
            this.controller=null;
            this.arrival=null;
            this.requiresConfirmation=true;
        }

        cancel(){
            this.controller?.abort();
            this.controller=null;
            this.arrival=null;
            this.pending=null;
        }
        stop(){ this.cancel(); super.stop(); }
        pause(){ this.cancel(); super.pause(); }

        update(fix,now=Date.now()){
            if(!this.active)return this.status();
            const previous=this.lastTime;
            const state=super.update(fix,now);
            if(this.pending && this.lastTime!==previous && this.count>0)this.arrival=fix;
            if(this.count===0 && this.pending){
                this.cancel();
            }
            return state;
        }

        async calculate(fix,now=Date.now()){
            if(this.stopped || this.paused || this.phase==='complete' || this.controller ||
               !fix || !validPoint([fix.longitude,fix.latitude]) || !Number.isFinite(fix.accuracy) ||
               fix.accuracy<0 || fix.accuracy>20 || !Number.isFinite(fix.time) ||
               now-fix.time>10000 || fix.time>now)throw Error('Fresh fix required');
            const origin=[fix.longitude,fix.latitude];
            const stage=this.active ? this.pending :
                (distance(origin,this.trailhead)+fix.accuracy<=35 ? 'ascent':'access');
            if(!stage || (this.active && this.arrival!==fix))throw Error('Arrival required');
            const ctrl=this.controller=new AbortController();
            const timer=setTimeout(()=>ctrl.abort(),10000);
            try{
                const res=await fetch('/api/routes/plan',{
                    method:'POST',headers:{'Content-Type':'application/json'},
                    cache:'no-store',credentials:'same-origin',redirect:'error',signal:ctrl.signal,
                    body:JSON.stringify({...this.reference,stage,fix:{
                        lon:fix.longitude,lat:fix.latitude,accuracy:fix.accuracy,time:fix.time
                    }})
                });
                if(!res.ok)throw Error('Stage unavailable');
                const result=await res.json();
                const line=result.geometry?.type==='LineString' ? result.geometry.coordinates :
                    result.geometry?.type==='MultiLineString' && result.geometry.coordinates?.length===1
                        ? result.geometry.coordinates[0] : null;
                const start=stage==='ascent' ? this.trailhead : origin;
                const end=stage==='ascent' ? this.summit : this.trailhead;
                if(ctrl.signal.aborted || this.controller!==ctrl || Date.now()-fix.time>10000 ||
                   result.revision!==this.reference.revision || result.stage!==stage ||
                   result.navigation_allowed!==true || result.coverage!=='reviewed_line' ||
                   result.validation!==(stage==='ascent'?'reviewed_endpoints':'reviewed_match') ||
                   !Number.isFinite(result.distance_m) || result.distance_m<=0 ||
                   !(result.duration_s===null || (Number.isFinite(result.duration_s)&&result.duration_s>0)) ||
                   !Array.isArray(line) || line.length<2 || line.length>100000 || !line.every(validPoint) ||
                   distance(start,line[0])>10 || distance(end,line.at(-1))>10)
                    throw Error('Stage did not match review');
                return result;
            }finally{
                clearTimeout(timer);
                if(this.controller===ctrl)this.controller=null;
            }
        }
    }

    if(typeof module!=="undefined" && module.exports){
        module.exports={SmartNavigation,Expedition,distance};
    }else{
        root.KurdwaySmartNavigation=SmartNavigation;
        root.KurdwayExpedition=Expedition;
    }

})(typeof globalThis!=="undefined"?globalThis:this);
