(function(root){
    "use strict";

    class ElevationNavigation {

        constructor(profile){

            if(!profile ||
                typeof profile.source!=="string" ||
                !profile.source.trim() ||
                profile.source.length>500
            ){
                throw Error("Elevation source required");
            }

            const samples=profile.samples;

            if(!Array.isArray(samples) ||
                samples.length<2 ||
                samples.length>100000
            ){
                throw Error("Invalid elevation profile");
            }

            this.source=profile.source;
            this.samples=[];

            let previous=-1;

            for(const p of samples){

                if(!p ||
                    !Number.isFinite(p.distance_m) ||
                    p.distance_m<0 ||
                    p.distance_m<=previous ||
                    !Number.isFinite(p.elevation_m) ||
                    p.elevation_m < -500 ||
                    p.elevation_m > 9000
                ){
                    throw Error("Invalid elevation sample");
                }

                this.samples.push({
                    distance_m:p.distance_m,
                    elevation_m:p.elevation_m
                });

                previous=p.distance_m;
            }

            if(this.samples[0].distance_m!==0){
                throw Error("Profile must start at zero");
            }

            this.total=this.samples.at(-1).distance_m;

            this.ascent=0;
            this.descent=0;
            this.highest=-Infinity;
            this.lowest=Infinity;

            this.remainingAscent=new Array(
                this.samples.length
            ).fill(0);

            this.remainingDescent=new Array(
                this.samples.length
            ).fill(0);

            for(let i=this.samples.length-1;i>=0;i--){

                const p=this.samples[i];

                this.highest=Math.max(
                    this.highest,p.elevation_m
                );

                this.lowest=Math.min(
                    this.lowest,p.elevation_m
                );

                if(i===this.samples.length-1)continue;

                const delta=
                    this.samples[i+1].elevation_m
                    -p.elevation_m;

                this.remainingAscent[i]=
                    this.remainingAscent[i+1]
                    +Math.max(0,delta);

                this.remainingDescent[i]=
                    this.remainingDescent[i+1]
                    +Math.max(0,-delta);
            }

            this.ascent=this.remainingAscent[0];
            this.descent=this.remainingDescent[0];
        }

        summary(){

            return {
                source:this.source,
                distance_m:this.total,
                ascent_m:Math.round(this.ascent),
                descent_m:Math.round(this.descent),
                highest_m:Math.round(this.highest),
                lowest_m:Math.round(this.lowest),
                samples:this.samples.length
            };
        }

        unavailable(reason){

            return {
                status:reason,
                elevation_m:null,
                remaining_ascent_m:null,
                remaining_descent_m:null
            };
        }

        update(progress){

            if(!progress ||
                progress.status!=="on_route" ||
                !Number.isFinite(progress.completed_m) ||
                !Number.isFinite(progress.total_m) ||
                !Number.isFinite(progress.accuracy_m) ||
                progress.accuracy_m<0 ||
                progress.accuracy_m>30
            ){
                return this.unavailable(
                    "position_unavailable"
                );
            }

            if(Math.abs(
                progress.total_m-this.total
            )>1){
                return this.unavailable(
                    "profile_length_mismatch"
                );
            }

            if(progress.completed_m<0 ||
                progress.completed_m>this.total+0.5
            ){
                return this.unavailable(
                    "invalid_progress"
                );
            }

            const distance=Math.min(
                this.total,progress.completed_m
            );

            let left=0;
            let right=this.samples.length-1;

            while(right-left>1){

                const mid=Math.floor((left+right)/2);

                if(this.samples[mid].distance_m<=distance){
                    left=mid;
                }else{
                    right=mid;
                }
            }

            const a=this.samples[left];
            const b=this.samples[right];

            const fraction=
                (distance-a.distance_m)/
                (b.distance_m-a.distance_m);

            const elevation=
                a.elevation_m+
                (b.elevation_m-a.elevation_m)*fraction;

            const partial=b.elevation_m-elevation;

            return {
                status:"available",
                source:this.source,
                elevation_m:Math.round(elevation),
                remaining_ascent_m:Math.round(
                    Math.max(0,partial)
                    +this.remainingAscent[right]
                ),
                remaining_descent_m:Math.round(
                    Math.max(0,-partial)
                    +this.remainingDescent[right]
                ),
                highest_m:Math.round(this.highest),
                distance_m:distance,
                progress_percent:Math.round(
                    100*distance/this.total
                ),
                elevation_type:"route_profile_estimate"
            };
        }
    }

    if(typeof module!=="undefined" && module.exports){
        module.exports={ElevationNavigation};
    }else{
        root.KurdwayElevationNavigation=
            ElevationNavigation;
    }

})(typeof globalThis!=="undefined"?globalThis:this);
