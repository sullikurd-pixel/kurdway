(function(root){
    "use strict";

    const R=6371000;
    const RAD=Math.PI/180;

    function validPoint(p){
        return Array.isArray(p)
            && p.length>=2
            && Number.isFinite(p[0])
            && Number.isFinite(p[1])
            && Math.abs(p[0])<=180
            && Math.abs(p[1])<=85;
    }

    function distance(a,b){
        const dlat=(b[1]-a[1])*RAD;
        const dlon=(b[0]-a[0])*RAD;

        const h=Math.sin(dlat/2)**2+
            Math.cos(a[1]*RAD)*
            Math.cos(b[1]*RAD)*
            Math.sin(dlon/2)**2;

        return 2*R*Math.asin(
            Math.sqrt(Math.min(1,h))
        );
    }

    function validateGeometry(geometry){

        const lines=geometry?.type==="LineString"
            ? [geometry.coordinates]
            : geometry?.type==="MultiLineString"
            ? geometry.coordinates
            : null;

        if(!Array.isArray(lines)||!lines.length)
            throw Error("Invalid route geometry");

        let count=0;

        for(const line of lines){

            if(!Array.isArray(line)||line.length<2)
                throw Error("Invalid route segment");

            count+=line.length;

            if(count>100000 || !line.every(validPoint))
                throw Error("Invalid route coordinates");
        }

        for(let i=1;i<lines.length;i++){

            if(distance(
                lines[i-1].at(-1),
                lines[i][0]
            )>5){
                throw Error("Disconnected route");
            }
        }

        return lines;
    }

    class LiveNavigation {

        static routeOrigin(position, now=Date.now()){
            const {longitude:lon,latitude:lat,accuracy}=position?.coords || {};
            const timestamp=position?.timestamp;
            if(!validPoint([lon,lat]) || !Number.isFinite(accuracy)
                || accuracy<0 || accuracy>100 || !Number.isFinite(timestamp)
                || !Number.isFinite(now) || timestamp>now || now-timestamp>10000){
                return null;
            }
            return {lat,lon};
        }

        constructor(geometry){

            this.segments=[];
            this.total=0;
            this.offCount=0;
            this.lastTime=0;
            this.lastProgress=null;

            const lines=validateGeometry(geometry);

            for(const line of lines){

                for(let i=1;i<line.length;i++){

                    const a=line[i-1].slice(0,2);
                    const b=line[i].slice(0,2);
                    const length=distance(a,b);

                    if(length===0)continue;

                    if(length>10000 ||
                        Math.abs(b[0]-a[0])>180){
                        throw Error(
                            "Unsupported route segment"
                        );
                    }

                    this.segments.push({
                        a,b,length,start:this.total
                    });

                    this.total+=length;
                }
            }

            if(!this.total)
                throw Error("Empty route");
        }

        reset(){
            this.offCount=0;
            this.lastTime=0;
            this.lastProgress=null;
        }

        locate(point){

            if(!validPoint(point))
                throw Error("Invalid GPS position");

            const candidates=[];

            for(const s of this.segments){

                const scale=R*RAD*
                    Math.cos(point[1]*RAD);

                const ax=(s.a[0]-point[0])*scale;
                const ay=(s.a[1]-point[1])*R*RAD;
                const bx=(s.b[0]-point[0])*scale;
                const by=(s.b[1]-point[1])*R*RAD;

                const dx=bx-ax;
                const dy=by-ay;
                const norm=dx*dx+dy*dy;

                if(!norm)continue;

                const t=Math.max(0,Math.min(
                    1,-(ax*dx+ay*dy)/norm
                ));

                const gap=Math.hypot(
                    ax+t*dx,
                    ay+t*dy
                );

                candidates.push({
                    gap,
                    progress:s.start+t*s.length
                });
            }

            let best=null;

            for(const c of candidates){
                if(!best||c.gap<best.gap)
                    best=c;
            }

            if(!best)throw Error("No usable route");

            const ambiguous=candidates.some(c=>
                c.gap<=best.gap+10 &&
                Math.abs(c.progress-best.progress)>100
            );

            return {...best,ambiguous};
        }

        update(fix,now=Date.now()){

            if(
                !fix ||
                !validPoint([
                    fix.longitude,fix.latitude
                ]) ||
                !Number.isFinite(fix.accuracy) ||
                fix.accuracy<0 ||
                fix.accuracy>30 ||
                !Number.isFinite(fix.time) ||
                fix.time>now ||
                now-fix.time>10000
            ){
                this.offCount=0;
                return {
                    status:"gps_unreliable",
                    remaining_m:null
                };
            }

            if(fix.time<=this.lastTime ||
                fix.time-this.lastTime<1000){

                return {
                    status:"duplicate_fix",
                    remaining_m:null
                };
            }

            const elapsed=(fix.time-this.lastTime)/1000;

            if(elapsed>15)this.offCount=0;

            this.lastTime=fix.time;

            const nearest=this.locate([
                fix.longitude,fix.latitude
            ]);

            const threshold=Math.max(
                60,fix.accuracy*2
            );

            if(nearest.gap>threshold){
                this.offCount++;
            }else{
                this.offCount=0;
            }

            if(nearest.gap>threshold){

                return {
                    status:this.offCount>=3
                        ?"off_route"
                        :"possible_deviation",
                    remaining_m:null,
                    deviation_m:Math.round(
                        nearest.gap
                    )
                };
            }

            if(nearest.ambiguous){

                return {
                    status:"ambiguous_position",
                    remaining_m:null
                };
            }

            if(
                this.lastProgress!==null &&
                elapsed<=15 &&
                Math.abs(
                    nearest.progress-this.lastProgress
                )>Math.max(100,elapsed*15)
            ){
                return {
                    status:"uncertain_progress",
                    remaining_m:null
                };
            }

            this.lastProgress=nearest.progress;

            const remaining=Math.max(
                0,this.total-nearest.progress
            );

            return {
                status:"on_route",
                total_m:Math.round(this.total),
                completed_m:Math.round(
                    nearest.progress
                ),
                remaining_m:Math.round(remaining),
                deviation_m:Math.round(nearest.gap),
                progress_percent:Math.round(
                    100*nearest.progress/this.total
                ),
                accuracy_m:fix.accuracy
            };
        }
    }

    if(typeof module!=="undefined"&&module.exports){

        module.exports={LiveNavigation,distance};

    }else{

        root.KurdwayLiveNavigation=LiveNavigation;
    }

})(typeof globalThis!=="undefined"?globalThis:this);
