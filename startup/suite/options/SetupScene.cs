using System;
using System.Windows;
using System.Windows.Media;

// The mountains behind the title. Drawn from code, so there is no picture to ship or license.
// The left side fades into the window color to keep the title readable.
public sealed class Scene : FrameworkElement {
    const double Wide=936,High=163;
    static readonly DrawingGroup picture=Draw();
    static Color Hex(int rgb,byte alpha=255){return Color.FromArgb(alpha,(byte)(rgb>>16),(byte)(rgb>>8),(byte)rgb);}
    static Brush Solid(int rgb,byte alpha=255){return new SolidColorBrush(Hex(rgb,alpha));}

    public Scene() {
        IsHitTestVisible=false;
        ClipToBounds=true;
        // The meter animates on top of thousands of small shapes. Keep them as one picture at the screen's own scale.
        Loaded+=(s,e)=>{var source=PresentationSource.FromVisual(this);
            CacheMode=new BitmapCache(source==null?1:source.CompositionTarget.TransformToDevice.M11);};
    }
    protected override void OnRender(DrawingContext d) {
        double w=ActualWidth,h=ActualHeight,scale=h/High;
        if(w<1 || h<1)return;
        var all=new Rect(0,0,w,h);
        d.DrawRectangle(Blend(new Point(0,1),0x14222E,0,0x264A60,.5,0x7FA3A8,1),null,all);
        d.PushTransform(new MatrixTransform(scale,0,0,scale,w-Wide*scale,0));
        d.DrawDrawing(picture);
        d.Pop();
        var veil=new LinearGradientBrush{StartPoint=new Point(0,0),EndPoint=new Point(1,0)};
        foreach(var stop in new[]{new[]{0,255},new[]{36,250},new[]{54,215},new[]{70,90},new[]{82,10},new[]{100,0}})
            veil.GradientStops.Add(new GradientStop(Hex(0x24292C,(byte)stop[1]),stop[0]/100.0));
        d.DrawRectangle(veil,null,all);
        var ground=new LinearGradientBrush{StartPoint=new Point(0,0),EndPoint=new Point(0,1)};
        ground.GradientStops.Add(new GradientStop(Hex(0x24292C,0),.42));
        ground.GradientStops.Add(new GradientStop(Hex(0x24292C,185),.72)); // Mist behind the line under the title.
        ground.GradientStops.Add(new GradientStop(Hex(0x24292C),1));
        d.DrawRectangle(ground,null,all);
    }
    static Brush Blend(Point end,int a,double x,int b,double y,int c,double z) {
        var brush=new LinearGradientBrush{StartPoint=new Point(0,0),EndPoint=end};
        brush.GradientStops.Add(new GradientStop(Hex(a),x));
        brush.GradientStops.Add(new GradientStop(Hex(b),y));
        brush.GradientStops.Add(new GradientStop(Hex(c),z));
        return brush;
    }
    static void Shape(StreamGeometryContext g,params double[] xy) {
        g.BeginFigure(new Point(xy[0],xy[1]),true,true);
        for(int i=2;i<xy.Length;i+=2)g.LineTo(new Point(xy[i],xy[i+1]),true,false);
    }
    static void Fill(DrawingContext d,Brush brush,Action<StreamGeometryContext> shapes) {
        var geometry=new StreamGeometry{FillRule=FillRule.Nonzero};
        using(var g=geometry.Open())shapes(g);
        geometry.Freeze();
        d.DrawGeometry(brush,null,geometry);
    }
    static void Tree(StreamGeometryContext g,Random random,double x,double y,double h) {
        Shape(g,x-h/60,y-h,x+h/60,y-h,x+h/60,y,x-h/60,y);
        for(int j=0;j<8;j++) {
            double level=y-h+j*h*.096,w=h*(.038+j*.015);
            Shape(g,x,level,x-w,level+h*.22,x,level+h*.18,x+w*(.75+random.NextDouble()*.45),level+h*.23);
        }
    }
    static void Ridge(DrawingContext d,Random random,int rgb,double h,double depth,double trees,int layer) {
        Fill(d,Solid(rgb),g=>{
            for(int x=0;x<Wide+10;x+=2) {
                double y=h+depth*(.56*Math.Sin(x/62.0+layer)+.33*Math.Cos(x/27.0+layer)+.12*Math.Sin(x/8.0))-random.NextDouble()*3;
                Shape(g,x,y,x+3.25,y,x+3.25,High+40,x,High+40);
                if(trees>0 && random.NextDouble()>.62)Tree(g,random,x,y+2,trees*(.25+random.NextDouble()*.75));
            }
        });
    }
    static void Summit(DrawingContext d,Random random,double x,double y,double scale,int shadow,int mid,int light,int snow) {
        d.PushTransform(new MatrixTransform(scale,0,0,scale,x,y));
        Fill(d,Solid(shadow),g=>Shape(g,-208,172,-101,94,-89,75,-69,68,-53,45,-43,47,-18,15,-12,15,0,0,
            19,28,37,35,65,74,98,90,156,153,192,176));
        Fill(d,Solid(snow),g=>{
            Shape(g,0,0,-12,22,-34,42,-45,61,-28,30,-17,15,-12,15);
            Shape(g,-51,46,-77,79,-60,55);
        });
        Fill(d,Solid(light),g=>Shape(g,3,10,19,28,37,35,66,75,32,42,16,34,24,47));
        Fill(d,Solid(mid),g=>{
            Shape(g,0,4,8,44,36,81,21,52,60,112,22,84,-8,28);
            Shape(g,47,69,68,79,96,93,130,130,82,103);
        });
        Fill(d,Solid(light),g=>Shape(g,-34,56,-19,38,-64,113,-40,68,-98,129));
        Fill(d,Solid(snow),g=>Shape(g,-11,28,-26,54,-14,43));
        for(int j=0;j<78;j++) {
            double u=random.Next(16,120),v=-u*(.21+random.NextDouble()*.72),l=random.Next(3,22);
            Fill(d,Solid(j%4==0?snow:j%3==0?shadow:light),g=>Shape(g,v,u,v-1,u+5,v-l,u+l*1.35));
        }
        d.Pop();
    }
    static DrawingGroup Draw() {
        var group=new DrawingGroup();
        using(var d=group.Open()) {
            var random=new Random(58); // A fixed seed. Everyone sees the same mountains.
            for(int j=0;j<120;j++) {
                double size=j%17==0?1:.55;
                d.DrawEllipse(Solid(0xEEF1EF,(byte)random.Next(60,170)),null,new Point(random.Next(330,935),random.Next(92)),size,size);
            }
            var moon=new Point(676,58);
            for(int i=7;i>0;i--)d.DrawEllipse(Solid(0xFFE0AB,12),null,moon,24*(1+i*.2),24*(1+i*.2));
            d.DrawEllipse(Solid(0xF3D8A4),null,moon,24,24);
            Ridge(d,random,0x46626F,High*.66,High*.14,0,6);
            Summit(d,random,893,62,.70,0x274456,0x40606F,0x7F9FA8,0xC4CDC8);
            Summit(d,random,572,64,.75,0x29485A,0x4C6C76,0x7E9FA0,0xDDCDB2);
            Summit(d,random,772,18,.79,0x1B3345,0x345969,0x90B0B9,0xF6EAD8);
            Summit(d,random,699,88,.51,0x274354,0x4D6F7F,0x93AEB8,0xCFD4CD);
            Ridge(d,random,0x203845,High*.80,High*.071,8.7,2);
            Ridge(d,random,0x1A2A33,High*.92,High*.070,15,0);
            Fill(d,Solid(0x111E27),g=>{
                for(int i=0;i<25;i++) {
                    int x=random.Next(804,953);
                    Tree(g,random,x,High+8,(x-800)*.79*(.23+random.NextDouble()*.42));
                }
                Tree(g,random,911,High+4,92);
                Tree(g,random,882,High+2,60);
            });
        }
        group.Freeze();
        return group;
    }
}
