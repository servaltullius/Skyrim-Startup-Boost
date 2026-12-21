using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

// Original illustration. The large welcome vista and the shorter working
// header use different horizons, keeping the title clear at both sizes.
internal static class North {
    static Color Hex(int rgb){return Color.FromArgb(255,Color.FromArgb(rgb));}
    static void Shape(Graphics g,int rgb,params float[] xy) {
        PointF[] points=new PointF[xy.Length/2];
        for(int i=0;i<points.Length;i++)points[i]=new PointF(xy[2*i],xy[2*i+1]);
        using(var b=new SolidBrush(Hex(rgb)))g.FillPolygon(b,points);
    }
    static void Tree(Graphics g,Random rng,Brush brush,float x,float y,float h){
        g.FillRectangle(brush,x-h/60,y-h,h/30,h);
        for(int j=0;j<8;j++){
            float level=y-h+j*h*.096f, w=h*(.038f+j*.015f);
            g.FillPolygon(brush,new[]{new PointF(x,level),new PointF(x-w,level+h*.22f),
                new PointF(x,level+h*.18f),new PointF(x+w*(.75f+(float)rng.NextDouble()*.45f),level+h*.23f)});
        }
    }
    static void Ridge(Graphics g,Random rng,int rgb,float h,float depth,float trees,int layer){
        using(var brush=new SolidBrush(Hex(rgb))){
            for(int x=0;x<947;x+=2){
                float y=h+depth*(float)(.56*Math.Sin(x/62.0+layer)+.33*Math.Cos(x/27.0+layer)+.12*Math.Sin(x/8.0))
                    -(float)rng.NextDouble()*3;
                g.FillRectangle(brush,x,y,3.25f,360-y);
                if(trees>0 && rng.NextDouble()>.62)Tree(g,rng,brush,x,y+2,trees*(.25f+(float)rng.NextDouble()*.75f));
            }
        }
    }
    static void Summit(Graphics g,Random r,float x,float y,float scale,int shadow,int mid,int light,int snow){
        GraphicsState saved=g.Save();
        g.TranslateTransform(x,y);g.ScaleTransform(scale,scale);
        Shape(g,shadow,-208,172,-101,94,-89,75,-69,68,-53,45,-43,47,-18,15,-12,15,0,0,
              19,28,37,35,65,74,98,90,156,153,192,176);
        Shape(g,mid,0,0,-7,34,-36,88,-24,86,-76,149,-196,164,-99,93,-89,75,-69,68,-53,45,-43,47,-18,15,-12,15);
        Shape(g,light,-5,12,-26,39,-31,40,-78,94,-69,72,-105,102,-88,76,-68,68,-53,45,-43,47,-18,15,-12,15,0,0);
        Shape(g,snow,0,0,-12,22,-34,42,-45,61,-28,30,-17,15,-12,15);
        Shape(g,snow,-51,46,-77,79,-60,55);
        Shape(g,light,3,10,19,28,37,35,66,75,32,42,16,34,24,47);
        Shape(g,mid,0,4,8,44,36,81,21,52,60,112,22,84,-8,28);
        Shape(g,mid,47,69,68,79,96,93,130,130,82,103);
        Shape(g,light,-34,56,-19,38,-64,113,-40,68,-98,129);
        Shape(g,snow,-11,28,-26,54,-14,43);
        for(int j=0;j<78;j++){
            float u=r.Next(16,120),v=-u*(.21f+(float)r.NextDouble()*.72f),l=r.Next(3,22);
            Shape(g,j%4==0?snow:j%3==0?shadow:light,v,u,v-1,u+5,v-l,u+l*1.35f);
        }
        g.Restore(saved);
    }
    public static Bitmap Vista(int width,int height,bool large){
        var bitmap=new Bitmap(width,height);
        using(var g=Graphics.FromImage(bitmap)){
            int h=large?314:163;
            g.ScaleTransform(width/936f,height/(float)h);
            g.SmoothingMode=SmoothingMode.AntiAlias;
            var r=new Random(58);
            using(var sky=new LinearGradientBrush(new Rectangle(0,0,936,h),Hex(0x0D2437),Hex(0xA0D6DD),90f)){
                sky.InterpolationColors=new ColorBlend{Positions=new[]{0f,.4f,.72f,1f},
                  Colors=new[]{Hex(0x0C2237),Hex(0x285674),Hex(0x92C0C4),Hex(0xF0D1A2)}};
                g.FillRectangle(sky,0,0,936,h);
            }
            // Soft aurora and scattered, irregular stars.
            for(int i=90;i>0;i--){
                using(var pen=new Pen(Color.FromArgb(3,82,255,197),2.0f))
                    g.DrawBezier(pen,176,-46+i,456,138-i,534,-29+i*.46f,924,-17-i*.5f);
            }
            using(var stars=new SolidBrush(Color.FromArgb(188,237,247,242))){
                for(int j=0;j<155;j++){
                    int x=r.Next(935),y=r.Next(h*2/3);float size=j%17==0?2f:1f;
                    g.FillEllipse(stars,x,y,size,size);
                }
            }
            float mx=large?656:690,my=large?111:71,rad=large?41:26;
            for(int i=7;i>0;i--){
                float a=rad*(1+i*.17f);
                using(var halo=new SolidBrush(Color.FromArgb(10,255,224,171)))g.FillEllipse(halo,mx-a,my-a,2*a,2*a);
            }
            using(var moon=new SolidBrush(Hex(0xFFE3AF)))g.FillEllipse(moon,mx-rad,my-rad,rad*2,rad*2);
            float k=large?1.34f:.79f;
            Ridge(g,r,0x648BA0,h*.66f,h*.14f,0,6);
            Summit(g,r,893,large?97:65,k*.88f,0x2B516D,0x4B728B,0x98BBC4,0xE0E5DC);
            Summit(g,r,572,h*.39f,k*.95f,0x28526A,0x5A818B,0x93B5B3,0xFCE4C5);
            Summit(g,r,large?775:772,large?50:20,k,0x17364F,0x335E75,0x9BBCC5,0xFFF1DA);
            Summit(g,r,large?688:699,large?154:93,k*.65f,0x274962,0x547D91,0xA4BFCA,0xE2E3D9);
            Ridge(g,r,0x204159,h*.80f,h*.071f,11*k,2);
            Ridge(g,r,0x142E41,h*.92f,h*.070f,19*k,0);
            using(var dark=new SolidBrush(Hex(0x0D2132))){
                for(int i=0;i<25;i++){
                    int x=r.Next(804,953);
                    Tree(g,r,dark,x,h+8,(x-800)*k*(.23f+(float)r.NextDouble()*.42f));
                }
                Tree(g,r,dark,911,h+4,117*k);
                Tree(g,r,dark,882,h+2,76*k);
            }
            using(var shade=new LinearGradientBrush(new Rectangle(0,h/2,936,h-h/2),Color.FromArgb(0,10,28,44),Color.FromArgb(108,10,28,44),90f))
                g.FillRectangle(shade,0,h/2,936,h-h/2);
            using(var veil=new LinearGradientBrush(new Rectangle(0,0,936,h),Hex(0x0B2133),Color.Transparent,0f)){
                veil.InterpolationColors=new ColorBlend{Positions=new[]{0f,.3f,.51f,.65f,.76f,1f},
                    Colors=new[]{Hex(0x0A2031),Hex(0x0E293D),Color.FromArgb(239,14,41,61),
                        Color.FromArgb(149,14,41,61),Color.FromArgb(0,14,41,61),Color.FromArgb(0,14,41,61)}};
                g.FillRectangle(veil,0,0,936,h);
            }
        }
        return bitmap;
    }
    public static void Star(Graphics g,float x,float y,float s,Color color) {
        GraphicsState state=g.Save();
        g.SmoothingMode=SmoothingMode.AntiAlias;g.TranslateTransform(x,y);
        using(var pen=new Pen(color,1.2f))
        using(var b=new SolidBrush(color)){
            g.DrawEllipse(pen,-s*.68f,-s*.68f,s*1.36f,s*1.36f);
            for(int i=0;i<4;i++){
                g.FillPolygon(b,new[]{new PointF(0,-s*1.18f),new PointF(-s*.24f,0),new PointF(0,0)});
                g.DrawLine(pen,0,-s*1.18f,s*.24f,0);g.RotateTransform(90);
            }
        }
        g.Restore(state);
    }
}
