using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.MathTools;

namespace Hansa
{
    /// <summary>Visible ship surfaces used by placement, including thin ropes and fittings outside the walking grid.
    /// Indexed once per design; slot visibility and moving part poses are supplied by the ship at query time.</summary>
    public sealed class PlacementMesh
    {
        /// <summary>Its faces that count: which of the mesh's quads each is, its four corners (12 numbers), the query that saw it last.</summary>
        sealed class Group
        {
            public readonly Dictionary<(int, int, int), List<int>> Cells = new();
            public int[] Index, Seen;
            public float[] Points;
            public Point Corner(int face,int k) => new Point(Points[12*face+3*k],Points[12*face+3*k+1],Points[12*face+3*k+2]);
        }
        readonly Dictionary<string, Group> groups = new();
        public readonly Dictionary<string,int[]> SlotRefs;
        public readonly Dictionary<string,OutfitQuads> OutfitQuads;
        int queryId;
        public int LastFace { get; private set; }
        readonly double[] insetBox = new double[6], worldBounds = new double[6], localBounds = new double[6];
        readonly float[] boxInverse = new float[16], groupInverse = new float[16];
        static int Cell(double n) => (int)Math.Floor(n);

        public static ShipSkinFile Prepare(ShipDefinition def,ShipSkinFile mesh)
        {
            if(mesh?.Groups==null || mesh.Groups.Keys.Any(k=>k.StartsWith("rig:shroud:"))) return mesh;
            var copy=new ShipSkinFile { Textures=mesh.Textures,SlotQuads=mesh.SlotQuads,OutfitQuads=mesh.OutfitQuads,
                Groups=mesh.Groups.ToDictionary(k=>k.Key,k=>k.Value.Select(q=>(float[])q.Clone()).ToArray()) };
            LateenShrouds.Split(def,copy);
            return copy;
        }

        /// <summary>
        /// Server, as it starts: each design's index made in the background, one after another. Reading a mesh file and
        /// sorting its faces takes most of a second, which the first ship of a design launched would else stop the game for.
        /// </summary>
        public static void Begin(Vintagestory.API.Common.ICoreAPI api,IEnumerable<ShipDefinition> ships)
        {
            System.Threading.Tasks.Task last=System.Threading.Tasks.Task.CompletedTask;
            foreach(var def in ships)
            {
                var built=def.SkinFile;
                byte[] data=built==null && def.Shapes?.Skin!=null
                    ? api.Assets.TryGet(Vintagestory.API.Common.AssetLocation.Create(def.Shapes.Skin,"ships").WithPathAppendixOnce(".json"))?.Data : null;
                if(built==null && data==null) continue;
                var log=api.Logger;
                def.PlacementLoad=last.ContinueWith(_=>
                {
                    try
                    {
                        var file=built??Newtonsoft.Json.JsonConvert.DeserializeObject<ShipSkinFile>(System.Text.Encoding.UTF8.GetString(data));
                        return new PlacementMesh(Prepare(def,file));
                    }
                    catch(Exception e)
                    {
                        log.Error("[ships] Couldn't read {0}'s mesh ahead, it is read when it's needed: {1}",def.Code,e);
                        return null;
                    }
                    finally { data=null; }
                },System.Threading.Tasks.TaskScheduler.Default);
                last=def.PlacementLoad;
            }
        }

        public sealed class RigPoseCache
        {
            public readonly Dictionary<string,(LateenRig Rig,LateenPose Pose,float[] Frame)> Lateens=new();
            internal readonly Dictionary<string,float[]> Frames=new();
            internal readonly float[] Furl=new float[16],Follow=new float[16],Mirror=new float[16];
        }

        /// <summary>Shared by drawing and placement: yards, follower ropes and cast-off shrouds from one trim snapshot.</summary>
        public static void RigPoses(ShipDefinition def,Dictionary<string,float[]> mats,float lee,double sheet,float fraction,SailSteps steps,RigPoseCache cache=null)
        {
            cache??=new RigPoseCache();var lateens=cache.Lateens;lateens.Clear();
            float[] Matrix(string key) {
                if(!mats.TryGetValue(key,out var m)) mats[key]=m=new float[16];
                return m;
            }
            foreach(var rig in LateenRig.Of(def)) {
                if(rig==null) continue;
                var pose=rig.Pose(lee,sheet,PartMotion.DrawnSail(rig.Def,steps.Sail(rig.Sail,fraction)));
                if(!cache.Frames.TryGetValue(rig.Yard.Code,out var frame)) cache.Frames[rig.Yard.Code]=frame=new float[16];
                rig.YardFrame(pose,frame);
                rig.Drawn(pose,frame,Matrix(rig.Yard.Code));
                lateens[rig.Yard.Code]=(rig,pose,frame);
            }
            foreach(var part in def.MovingParts) {
                if(part.Kind!="follow") continue;
                mats.TryGetValue(part.Follow??"",out var follow);
                bool onLateen=lateens.TryGetValue(part.Follow??"",out var lt);
                if(onLateen) follow=lt.Frame;
                int si=part.Sail==null?-1:Array.FindIndex(def.Sails,s=>s.Code==part.Sail);
                if(follow!=null && si>=0) {
                    var sail=def.Sails[si];
                    float set=onLateen?lt.Pose.Frac:PartMotion.DrawnSail(sail,steps.Sail(si,fraction));
                    if(sail.Roll!=null) new RolledSail(sail,set).TipMatrix(part.Tip,cache.Furl);
                    else PartMotion.FurlMatrix(sail,set,cache.Furl);
                    Mat4f.Mul(cache.Follow,follow,cache.Furl);follow=cache.Follow;
                }
                mats.TryGetValue(part.AnchorFollow??"",out var anchor);
                var m=Matrix(part.Code);PartMotion.FollowMatrix(part,follow,m,anchor);
                if(onLateen && lt.Pose.Mirror) { Array.Copy(m,cache.Mirror,16);lt.Rig.Drawn(lt.Pose,cache.Mirror,m); }
            }
            foreach(var shroud in LateenShrouds.Of(def)) {
                var m=Matrix(shroud.Group);
                if(LateenShrouds.SetUp(def,shroud,lee,fraction)) Mat4f.Identity(m);
                else LateenShrouds.HangMatrix(shroud,m);
            }
        }

        public PlacementMesh(ShipSkinFile mesh)
        {
            SlotRefs=mesh?.SlotQuads;
            OutfitQuads=mesh?.OutfitQuads;
            foreach (var g in mesh?.Groups ?? new Dictionary<string, float[][]>())
            {
                if (g.Key == "shot" || g.Key.Contains("bottomclad") || RolledSail.Canvas(g.Key) || g.Key.StartsWith(LateenShrouds.ExportPrefix)) continue;
                int count = g.Value.Length, n = 0;
                var group = groups[g.Key] = new Group { Index = new int[count], Points = new float[12 * count] };
                var p = group.Points;
                for (int i = 0; i < count; i++)
                {
                    var q = g.Value[i];
                    if (q == null || q.Length < 33) continue;
                    for (int k = 0; k < 4; k++) for (int a = 0; a < 3; a++) p[12 * n + 3 * k + a] = q[1 + 8 * k + a];
                    int o = 12 * n;
                    double ux = (double)p[o+3]-p[o], uy = (double)p[o+4]-p[o+1], uz = (double)p[o+5]-p[o+2], vx = (double)p[o+6]-p[o], vy = (double)p[o+7]-p[o+1], vz = (double)p[o+8]-p[o+2];
                    double cx = uy*vz-uz*vy, cy = uz*vx-ux*vz, cz = ux*vy-uy*vx;
                    if (cx*cx+cy*cy+cz*cz < 1e-16) continue;
                    int Low(int a) => Cell(Math.Min(Math.Min(p[o+a],p[o+3+a]),Math.Min(p[o+6+a],p[o+9+a])));
                    int High(int a) => Cell(Math.Max(Math.Max(p[o+a],p[o+3+a]),Math.Max(p[o+6+a],p[o+9+a])));
                    int x1 = High(0), y0 = Low(1), y1 = High(1), z0 = Low(2), z1 = High(2);
                    for (int x = Low(0); x <= x1; x++)
                        for (int y = y0; y <= y1; y++)
                            for (int z = z0; z <= z1; z++)
                            {
                                if (!group.Cells.TryGetValue((x,y,z), out var list)) group.Cells[(x,y,z)] = list = new();
                                list.Add(n);
                            }
                    group.Index[n++] = i;
                }
                if (n < count) { Array.Resize(ref group.Index, n); Array.Resize(ref group.Points, 12 * n); }
                group.Seen = new int[n];
            }
        }

        public static double[] Bounds(IEnumerable<double[]> points) => new[] {
            points.Min(p=>p[0]), points.Min(p=>p[1]), points.Min(p=>p[2]),
            points.Max(p=>p[0]), points.Max(p=>p[1]), points.Max(p=>p[2]) };

        /// <summary>The first drawn group penetrating the box (touching its outside is allowed), or null; `room`: only what of it lies in there (her space) counts.</summary>
        public string Hit(double[] box, Func<string,int,bool> visible = null, Func<string,float[]> pose = null, float[] boxPose = null,
            Func<string,float[]> inversePose = null, double[] contact = null, double[] footContact = null, double[] room = null)
        {
            const double inset = 0.003;
            var b = insetBox;
            Array.Copy(box,b,6);
            for (int a=0;a<3;a++) { b[a]+=inset; b[a+3]-=inset; if (b[a]>=b[a+3]) return null; }
            float[] inverseBox=null;
            var worldQuery=b;
            if(boxPose!=null) {
                inverseBox=boxInverse;Mat4f.Invert(inverseBox,boxPose);
                TransformBounds(b,boxPose,worldBounds);worldQuery=worldBounds;
            }
            if(room!=null) room=new[] { room[0]+inset,room[1]+inset,room[2]+inset,room[3]-inset,room[4]-inset,room[5]-inset };
            foreach(var g in groups)
            {
                var m = pose?.Invoke(g.Key);
                var query=worldQuery;
                if(m != null)
                {
                    var inv=inversePose?.Invoke(g.Key);
                    if(inv==null) { inv=groupInverse;if(Mat4f.Invert(inv,m)==null) continue; }
                    TransformBounds(worldQuery,inv,localBounds);query=localBounds;
                }
                int seen=++queryId;
                for(int x=Cell(query[0]);x<=Cell(query[3]);x++)
                    for(int y=Cell(query[1]);y<=Cell(query[4]);y++)
                        for(int z=Cell(query[2]);z<=Cell(query[5]);z++)
                        {
                            if(!g.Value.Cells.TryGetValue((x,y,z),out var list)) continue;
                            foreach(var f in list)
                            {
                                if(g.Value.Seen[f]==seen) continue;g.Value.Seen[f]=seen;
                                if(visible != null && !visible(g.Key,g.Value.Index[f])) continue;
                                var a=g.Value.Corner(f,0).Transform(m);var c=g.Value.Corner(f,2).Transform(m);
                                bool deckContact=!g.Key.StartsWith("part:") && !g.Key.StartsWith("rig:") && !g.Key.StartsWith("slot:hull");
                                if(Intersects(a,g.Value.Corner(f,1).Transform(m),c,b,deckContact?contact:null,deckContact?footContact:null,boxPose,inverseBox,room) ||
                                   Intersects(a,c,g.Value.Corner(f,3).Transform(m),b,deckContact?contact:null,deckContact?footContact:null,boxPose,inverseBox,room)) { LastFace=g.Value.Index[f];return g.Key; }
                            }
                        }
            }
            return null;
        }

        public static void TransformBounds(double[] b,float[] m,double[] result)
        {
            for(int a=0;a<3;a++) { result[a]=double.MaxValue;result[a+3]=double.MinValue; }
            for(int k=0;k<8;k++) {
                var p=new Point(b[(k&1)==0?0:3],b[(k&2)==0?1:4],b[(k&4)==0?2:5]).Transform(m);
                for(int a=0;a<3;a++) { result[a]=Math.Min(result[a],p[a]);result[a+3]=Math.Max(result[a+3],p[a]); }
            }
        }
        public static IEnumerable<double[]> Corners(double[] b)
        {
            for(int k=0;k<8;k++) yield return new[] { b[(k&1)==0?0:3],b[(k&2)==0?1:4],b[(k&4)==0?2:5] };
        }
        public static double[] Transform(float[] m,double[] p) => new double[] {
            m[0]*p[0]+m[4]*p[1]+m[8]*p[2]+m[12],m[1]*p[0]+m[5]*p[1]+m[9]*p[2]+m[13],m[2]*p[0]+m[6]*p[1]+m[10]*p[2]+m[14] };
        readonly struct Point
        {
            public readonly double X,Y,Z;
            public Point(double x,double y,double z) { X=x;Y=y;Z=z; }
            public double this[int a] => a==0?X:a==1?Y:Z;
            public Point Transform(float[] m) => m==null?this:new Point(m[0]*X+m[4]*Y+m[8]*Z+m[12],m[1]*X+m[5]*Y+m[9]*Z+m[13],m[2]*X+m[6]*Y+m[10]*Z+m[14]);
        }
        /// <summary>A polygon cut to a box; false if nothing of it is left.</summary>
        static bool Cut(Span<Point> polygon,Span<Point> next,ref int count,double[] box)
        {
            for(int axis=0;axis<3;axis++) for(int side=0;side<2;side++)
            {
                double sign=side==0?1:-1, plane=box[axis+(side==0?0:3)];
                int n=0;
                for(int i=0;i<count;i++)
                {
                    var p=polygon[i];var q=polygon[(i+1)%count];
                    double dp=sign*(p[axis]-plane),dq=sign*(q[axis]-plane);
                    if(dp>=0) next[n++]=p;
                    if((dp>=0)!=(dq>=0)) { double t=dp/(dp-dq);next[n++]=new Point(p.X+t*(q.X-p.X),p.Y+t*(q.Y-p.Y),p.Z+t*(q.Z-p.Z)); }
                }
                next.Slice(0,n).CopyTo(polygon);count=n;
                if(count<3) return false;
            }
            return true;
        }
        /// <summary>Does a triangle in her space reach into the box (in its own space: `inverse`, back by `boxPose`), where it lies in the room?</summary>
        static bool Intersects(Point a,Point b,Point c,double[] box,double[] contact,double[] footContact,float[] boxPose,float[] inverse,double[] room)
        {
            Span<Point> polygon=stackalloc Point[16];Span<Point> next=stackalloc Point[16];     // three corners, and at most one more for each plane
            polygon[0]=a;polygon[1]=b;polygon[2]=c;int count=3;
            if(room!=null && !Cut(polygon,next,ref count,room)) return false;
            if(inverse!=null) for(int i=0;i<count;i++) polygon[i]=polygon[i].Transform(inverse);
            if(!Cut(polygon,next,ref count,box)) return false;
            for(int which=0;which<2;which++) {
                var region=which==0?contact:footContact;if(region==null) continue;
                bool inside=true;
                for(int i=0;i<count;i++) for(int axis=0;axis<3;axis++)
                    if(polygon[i].Transform(boxPose)[axis]<region[axis]-.003 || polygon[i].Transform(boxPose)[axis]>region[axis+3]+.003) inside=false;
                if(inside) return false;
            }
            return true;
        }
    }
}
