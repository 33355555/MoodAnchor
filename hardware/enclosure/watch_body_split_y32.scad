// Coordinates in the specification are centimetres.
// Output geometry uses millimetres, suitable for STL export.
// Inner cavity: x=0..4.2, y=0..5.5, z=0..2.15 cm.
// Shell grows outward by 0.2 cm on all six faces.
// Windows cut through shell AND any intersecting solid features.

wall = 0.2; // cm = 2 mm
eps = 0.01; // cutter overrun, cm

module box_between(a, b) {
    translate(a) cube([b[0]-a[0], b[1]-a[1], b[2]-a[2]]);
}

// Outer-shell rounding only; radius in cm. Overall bounds stay unchanged.
outer_radius = 0.1; // R1 mm
module rounded_box_between(a, b, r) {
    translate([a[0]+r,a[1]+r,a[2]+r])
        minkowski() {
            cube([b[0]-a[0]-2*r,b[1]-a[1]-2*r,b[2]-a[2]-2*r]);
            sphere(r=r,$fn=32);
        }
}

module model_cm() {
    difference() {
        union() {
            // Closed exterior shell around the specified inner cavity.
            difference() {
                rounded_box_between([-wall,-wall,-wall],
                            [4.2+wall,5.5+wall,2.15+wall],outer_radius);
                box_between([0,0,0], [4.2,5.5,2.15]);
            }

            // Specified solid volumes inside the cavity.
            box_between([0,0,0.45], [0.5,3.2,0.55]);
            box_between([4.1,0,0.45], [4.2,3.2,0.55]);
            box_between([0,5.1,1.05], [4.2,5.5,2.15]);
        }

        // Right window: x=4.2 plane, y=0..5.5, z=0.7..1.35.
        // Overrun the inner wall slightly to avoid coplanar faces.
        box_between([4.2-eps,0,0.7],
                    [4.2+wall+eps,5.5,1.35]);

        // Top window: z=2.15 plane, x=1..1.55, y=3.2..4.5.
        box_between([1,3.2,2.15-eps],
                    [1.55,4.5,2.15+wall+eps]);

        // Bottom window: z=0 plane, x=3.2..4.2, y=1.6..3.8.
        box_between([3.2,1.6,-wall-eps], [4.2,3.8,eps]);
    }
}



// Simplified one-piece watch with a single rounded strap frame.
// All dimensions below are millimetres. Rounded M2 ears retained.
$fn = 48;
strap_width = 46;
strap_height = 1.2; // nominal thin-strap clearance
strap_center_x = 21;
top_z = 23.5;
frame_radius = 1.5;
slot_radius = 0.3;

module rounded_box_mm(a, size, r) {
    translate([a[0]+r,a[1]+r,a[2]+r])
        minkowski() {
            cube([size[0]-2*r,size[1]-2*r,size[2]-2*r]);
            sphere(r=r,$fn=32);
        }
}

module strap_passage() {
    // Rounded slot profile in XZ, extruded through Y.
    // Overall opening: X=-2..44, Z=23.5..24.7 mm.
    hull() {
        for (x = [strap_center_x-strap_width/2+slot_radius,
                  strap_center_x+strap_width/2-slot_radius])
            for (z = [top_z+slot_radius,top_z+strap_height-slot_radius])
                translate([x,26,z]) rotate([-90,0,0])
                    cylinder(r=slot_radius,h=12);
    }
}

// Low arch merges directly into the two upper mounting ears.
// Rounded sweeps replace the rectangular side supports.
arch_radius = 1.1; // 2.2 mm rounded ribbon thickness
function bezier(a,b,c,d,t) =
    a*pow(1-t,3)+b*3*pow(1-t,2)*t+c*3*(1-t)*t*t+d*t*t*t;
// Tangent-continuous shoulder curves and a very shallow crown.
left_curve = [for(i=[0:16])
    bezier([-6,18],[-6,23.5],[-5,25.8],[-2,25.8],i/16)];
crown = [[44,25.8]]; // straight crown, same geometry without redundant segments
right_curve = [for(i=[1:16])
    bezier([44,25.8],[47,25.8],[48,23.5],[48,18],i/16)];
arch_points = concat(left_curve,crown,right_curve);
module arch_node(p) {
    for (y = [28+arch_radius,36-arch_radius])
        translate([p[0],y,p[1]]) sphere(r=arch_radius,$fn=24);
}
module strap_frame() {
    difference() {
        union() {
            for (i = [0:len(arch_points)-2])
                hull() {
                    arch_node(arch_points[i]);
                    arch_node(arch_points[i+1]);
                }
        }
        strap_passage();
    }
}

// Four compact rounded M2 mounting ears. Existing hole axes retained.
// Capsule-shaped mounting pads blend into the swept shoulders.
module mounting_ears() {
    for (side=[0,1])
        for (z=[3]) // Upper pads removed: upper mounting material follows root silhouette.
            if (z==3) {
                // Flattened half-cylinder along Y, flat root against shell.
                // Rounded bounds: Z=-1..7 mm; shell bottom is Z=-2 mm.
                // Outer arc reaches X=-9.4 or 51.4; hole axes unchanged.
                translate([side==0?-1:43,0,3])
                    scale([side==0?-1:1,1,1])
                        minkowski() {
                            translate([0,35.4,0]) rotate([90,0,0])
                                linear_extrude(height=6.8)
                                    polygon(concat(
                                        [[0,-3.4]],
                                        [for(a=[-90:3:90])
                                            [7.8*cos(a),3.4*sin(a)]],
                                        [[0,3.4]]));
                            sphere(r=0.6,$fn=32);
                        }
            } else hull() {
                for(x=side==0?[-6,-3.5]:[45.5,48])
                    for(y=[31.4,32.6])
                        translate([x,y,z]) sphere(r=3.4,$fn=40);
                // Broad root attaches the pad to the shell.
                translate([side==0?-2.5:43,29.5,z-2.1])
                    cube([1.5,5,4.2]);
                if(z==18)
                    for(y=[29.1,34.9])
                        translate([side==0?-5.7:47.7,y,21.7])
                            sphere(r=1.1,$fn=32);
            }
}
// Gradually thickening shoulder, swept as a smooth flared section.
// Each section widens toward the shell rather than adding a separate gusset.
// XZ boundary is sampled from cubic Bezier curves with tangent transitions.
function shoulder_curve(a,b,c,d,n=20) =
    [for(i=[0:n]) bezier(a,b,c,d,i/n)];
// Outer shoulder follows the upper M2 ear centered at (-6,18).
// Tangents turn down toward the ear and follow its lower circular contour.
shoulder_profile = concat(
    shoulder_curve([-3.4,25.6],[-5.6,25.5],[-8.6,22],[-8.6,18]),
    shoulder_curve([-8.6,18],[-8.6,16.564],[-7.436,15.4],[-6,15.4]),
    shoulder_curve([-6,15.4],[-3.4,15.4],[-1.1,17.3],[-1.1,20]),
    shoulder_curve([-1.1,20],[-1.1,21.6],[-1.2,22.8],[-1.9,23.1]),
    shoulder_curve([-1.9,23.1],[-2.6,23.4],[-2.2,25.3],[-3.4,25.6])
);

module direct_shell_roots() {
    for (side=[0,1])
        difference() {
            // Rounded front/back edges; a single flowing shoulder silhouette.
            minkowski() {
                translate([0,35.2,0]) rotate([90,0,0])
                    linear_extrude(height=6.4)
                        polygon([for(p=shoulder_profile)
                            [side==0?p[0]:42-p[0],p[1]]]);
                sphere(r=0.8,$fn=24);
            }
            strap_passage();
        }
}

module mounting_holes() {
    for (x = [-6,48])
        for (z = [3,18]) {
            translate([x,27,z]) rotate([-90,0,0])
                cylinder(d=2.4,h=10);
            translate([x,34.2,z]) rotate([-90,0,0])
                cylinder(d=4.2/cos(30),h=2,$fn=6);
        }
}
// Upper beam center Y=27.5 mm. Mounting ears and lower roots stay fixed.
// Linear Y displacement through the connector height, not a rigid offset.
beam_offset_y = -4.5;
transition_bottom_z = 18;
transition_top_z = 24.7;
module original_bridge_and_roots() {
    union() {
        strap_frame();
        direct_shell_roots();
    }
}
module z_slice(lo,hi) {
    intersection() {
        original_bridge_and_roots();
        translate([-30,-30,lo]) cube([110,120,hi-lo]);
    }
}
module transitioned_bridge() {
    z_slice(-10,transition_bottom_z);
    k = beam_offset_y/(transition_top_z-transition_bottom_z);
    // y' = y + k*(z-transition_bottom_z): linear shear through the roots.
    multmatrix([[1,0,0,0],
                [0,1,k,-k*transition_bottom_z],
                [0,0,1,0],
                [0,0,0,1]])
        z_slice(transition_bottom_z,transition_top_z);
    translate([0,beam_offset_y,0]) z_slice(transition_top_z,40);
}
module complete_watch() {
difference() {
    union() {
        scale([10,10,10]) model_cm();
        transitioned_bridge();
        mounting_ears();
    }
    mounting_holes();
}

}

// Cut exactly at original Y=32 mm, without removing a kerf.
part = "layout"; // "front", "rear", "assembled", "layout"
cut_y = 32;
module front_part() {
    intersection() {
        complete_watch();
        translate([-30,-30,-20]) cube([110,cut_y+30,80]);
    }
}
module rear_part() {
    intersection() {
        complete_watch();
        translate([-30,cut_y,-20]) cube([110,80,80]);
    }
}
if (part=="front") front_part();
else if (part=="rear") rear_part();
else if (part=="assembled") complete_watch();
else {
    front_part();
    translate([75,0,0]) rear_part();
}
