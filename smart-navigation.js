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

    if(typeof module!=="undefined" && module.exports){
        module.exports={SmartNavigation,distance};
    }else{
        root.KurdwaySmartNavigation=SmartNavigation;
    }

})(typeof globalThis!=="undefined"?globalThis:this);
