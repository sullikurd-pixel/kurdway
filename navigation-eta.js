(function(root){
    "use strict";

    class NavigationETA {

        constructor(){
            this.reset();
        }

        reset(){
            this.samples=[];
            this.last=null;
            this.phase=null;
        }

        unavailable(reason){
            return {
                status:reason,
                remaining_s:null,
                arrival_at:null,
                speed_kmh:null
            };
        }

        update(data,now=Date.now()){

            if(!data ||
                !Number.isFinite(now) ||
                !['access','ascent','return'].includes(data.phase)
            ){
                this.reset();
                return this.unavailable("invalid_phase");
            }

            if(this.phase!==data.phase){
                this.reset();
                this.phase=data.phase;
            }

            if(
                data.paused ||
                data.stopped ||
                data.status!=="on_route" ||
                !Number.isFinite(data.accuracy_m) ||
                data.accuracy_m<0 ||
                data.accuracy_m>30 ||
                !Number.isFinite(data.completed_m) ||
                data.completed_m<0 ||
                !Number.isFinite(data.remaining_m) ||
                data.remaining_m<0 ||
                !Number.isFinite(data.time) ||
                data.time>now ||
                now-data.time>10000
            ){
                this.reset();
                return this.unavailable("gps_unreliable");
            }

            const current={
                time:data.time,
                progress:data.completed_m
            };

            if(!this.last){
                this.last=current;
                return this.unavailable("collecting");
            }

            const dt=(current.time-this.last.time)/1000;

            if(dt<1){
                return this.unavailable("duplicate_fix");
            }

            if(dt>30){
                this.samples=[];
                this.last=current;
                return this.unavailable("interrupted");
            }

            if(dt<5){
                return this.unavailable("collecting");
            }

            const delta=current.progress-this.last.progress;
            const speed=delta/dt;

            this.last=current;

            if(delta<0 || speed>3.5){
                this.samples=[];
                return this.unavailable("uncertain_progress");
            }

            this.samples.push({
                distance:delta,
                seconds:dt
            });

            while(this.samples.length>120){
                this.samples.shift();
            }

            let seconds=this.samples.reduce(
                (n,s)=>n+s.seconds,0
            );

            while(seconds>180 && this.samples.length>1){
                seconds-=this.samples.shift().seconds;
            }

            const metres=this.samples.reduce(
                (n,s)=>n+s.distance,0
            );

            if(seconds<60 || metres<30){
                return this.unavailable("collecting");
            }

            const average=metres/seconds;

            if(average<0.15 || speed<0.05){
                return this.unavailable("stationary");
            }

            const remaining=Math.ceil(
                data.remaining_m/average
            );

            if(!Number.isFinite(remaining) ||
                remaining>172800
            ){
                return this.unavailable("estimate_unavailable");
            }

            return {
                status:"estimated",
                remaining_s:remaining,
                arrival_at:now+remaining*1000,
                speed_kmh:Math.round(average*36)/10,
                measured_seconds:seconds,
                measured_distance_m:metres,
                confidence:"preliminary"
            };
        }
    }

    if(typeof module!=="undefined"&&module.exports){
        module.exports={NavigationETA};
    }else{
        root.KurdwayNavigationETA=NavigationETA;
    }

})(typeof globalThis!=="undefined"?globalThis:this);
