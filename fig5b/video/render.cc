// Render a rigid vehicle, water column, drifting particles and surveyed surface in world metres.
// Embree 4 single-ray ABI. Mesh positions and normals come from assets.py.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <dlfcn.h>
#include <fstream>
#include <random>
#include <thread>
#include <vector>
using namespace std;
struct V{float x,y,z;
V operator+(V b)const{return{x+b.x,y+b.y,z+b.z};}
V operator-(V b)const{return{x-b.x,y-b.y,z-b.z};}
V operator*(V b)const{return{x*b.x,y*b.y,z*b.z};}
V operator*(float k)const{return{x*k,y*k,z*k};}
};
float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
V cross(V a,V b){return{a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
V unit(V v){return v*(1.f/sqrtf(max(1.e-17f,dot(v,v))));}
float sat(float v){return min(1.f,max(0.f,v));}
V mix(V a,V b,float t){return a*(1-t)+b*t;}
struct alignas(16) Hit{V o;float tn;V d;float time;float tf;unsigned mask,id,flags;V ng;float u,v;unsigned pi,gi,inst[20];};
struct Tri{V a,b,c,na,nb,nc,rgb;};
void* dll;
template<class F> F fn(const char*n){auto f=(F)dlsym(dll,n);if(!f){fprintf(stderr,"missing %s\n",n);exit(1);}return f;}
void(*isect)(void*,Hit*,void*);void* dev;
struct Mesh{
 void*scene;vector<Tri> t;
 void load(const char*file){
  ifstream in(file,ios::binary|ios::ate);if(!in)exit(3);
  t.resize(in.tellg()/sizeof(Tri));in.seekg(0);in.read((char*)t.data(),t.size()*sizeof(Tri));
  scene=fn<void*(*)(void*)>("rtcNewScene")(dev);
  auto g=fn<void*(*)(void*,int)>("rtcNewGeometry")(dev,0);
  auto buf=fn<void*(*)(void*,int,unsigned,int,size_t,size_t)>("rtcSetNewGeometryBuffer");
  auto v=(V*)buf(g,1,0,0x9003,12,t.size()*3);
  auto idx=(unsigned*)buf(g,0,0,0x5003,12,t.size());
  if(!idx||!v)exit(4);
  for(size_t j=0;j<t.size();j++){size_t i=j*3;v[i]=t[j].a;v[i+1]=t[j].b;v[i+2]=t[j].c;idx[i]=i;idx[i+1]=i+1;idx[i+2]=i+2;}
  fn<void(*)(void*)>("rtcCommitGeometry")(g);
  fn<unsigned(*)(void*,void*)>("rtcAttachGeometry")(scene,g);
  fn<void(*)(void*)>("rtcReleaseGeometry")(g);
  fn<void(*)(void*)>("rtcCommitScene")(scene);
 }
 bool hit(V o,V d,float lim,Hit&h)const{
  h.o=o;h.tn=.00014f;h.d=d;h.tf=lim;h.time=0;h.mask=h.gi=~0U;h.id=h.flags=0;
  isect(scene,&h,nullptr);return h.gi!=~0U;
 }
 V normal(Hit&h)const{
  const auto&a=t[h.pi];
  V n=unit(a.na*(1-h.u-h.v)+a.nb*h.u+a.nc*h.v);
  return dot(n,h.d)>0?n*(-1):n;
 }
};
Mesh boat,ice;
V sun=unit({-.3f,.45f,1.f}),up{0,0,1},rpos,eye,lookdir,rightward,vertical;
float trans,clockt,light,F;int shot,w,h;
V shade(V d,float&dst){
 float vz=sat(d.z*.95f+.30f);
 V fog=mix({.003,.038,.082},{.038,.195,.246},vz);
 Hit a;
 if(boat.hit(eye-rpos,d,5,a)){
  V p=a.o+d*a.tf,n=boat.normal(a),rgb=boat.t[a.pi].rgb;
  V key=unit({.28f,-.39f,1.f});
  Hit sh;
  float shadow=boat.hit(p+n*.00038f,key,1.1,sh)?.13f:1.f;
  float rim=powf(sat(1.f+dot(n,d)),3.f);
  float spec=powf(sat(dot(n,unit(key-d))),36.f);
  float skylight=.114f+.134f*sat(.55f+.52f*n.z)+.60f*sat(dot(n,key))*shadow;
  float surface=light*(.89+.075*sinf(p.x*24+p.y*15+clockt*.9)+.04*sinf(11*p.z-2*clockt));
  V c=(rgb*V{.36,.73,.86}*skylight+V{.25,.55,.67}*(spec*.78f*shadow+rim*.19f*sat(n.z+.48f)))*surface;
  dst=a.tf;
  return mix(c,fog,1-expf(-.205f*dst));
 }
 dst=95;
 if(ice.hit(eye,d,86,a)){
  dst=a.tf;
  V p=eye+d*dst,n=ice.normal(a);
  float f=sinf(5*p.x+2*p.y+sinf(3*p.z))*.035f+sinf(11*p.y-3*p.x+5*p.z)*.023f;
  float lum=(.24f+.81f*sat(dot(n,unit({-.66f,-.34f,-.78f})))+f)*expf(min(0.f,(p.z+1.3f)*.245f));
  float edge=powf(1-sat(-dot(n,d)),3.f);
  V c=mix({.035,.125,.175},{.66,.96,.99},sat(lum)) +V{.16,.25,.29}*edge;
  return mix(c,fog,1-expf(-.0205f*dst));
 }
 return fog;
}
struct Speck{V loc;float size,al;};
vector<Speck> snow;vector<V> pixels;vector<float> depth;vector<unsigned char> bytes;
void render(float f){
 float s=f*f*(3-2*f);
 float ang=shot?(-2.74f+1.03f*s):(-.40f-1.57f*s);
 float rad=shot?(1.18f+.84f*s):(1.62f-.55f*s+.19f*f);
 eye=rpos+V{rad*cosf(ang),rad*sinf(ang),-.11f-.16f*cosf(s*3.14f)};
 V target=rpos+V{.04f-.09f*s,0,.253f*rad};
 if(shot)target=rpos+V{.07f,.03f,rad*(.22f+.141f*s)};
 lookdir=unit(target-eye);rightward=unit(cross(lookdir,up));vertical=cross(rightward,lookdir);
 F=w*.79f;
 light=.76f+.12f*sinf(.33f*rpos.x+.2f)+.04f*sinf(1.45f*rpos.x);
 atomic<int> next{0};
 auto worker=[&](){
  while(true){int y=next.fetch_add(1);if(y>=h)break;
   for(int x=0;x<w;x++){
    int i=y*w+x;float u=(x+.5f-w*.5f)/F,v=(.5f*h-y-.5f)/F,dist;
    V d=unit(lookdir+rightward*u+vertical*v);
    auto p=shade(d,dist);
    if(dist<5){
     for(auto uv:{V{.35,.13,0},V{-.15,.32,0},V{-.25,-.3,0}}){
      float dd;p=p+shade(unit(d+rightward*(uv.x/F)+vertical*(uv.y/F)),dd);}
     p=p*.25f;
    }
    pixels[i]=p*(1-.41f*(u*u+v*v));depth[i]=dist;
   }
  }
 };
 vector<thread> pool;for(int n=0;n<6;n++)pool.emplace_back(worker);for(auto&t:pool)t.join();
 for(auto&q:snow){
  V v=q.loc+V{clockt*.072f,clockt*-.039f,-clockt*.021f}-eye;
  float z=dot(v,lookdir);if(z<.38f||z>13)continue;
  float u=dot(v,rightward)*F/z+w*.5f,yy=h*.5f-dot(v,vertical)*F/z;
  if(u<-7||u>w+7||yy<-7||yy>h+7)continue;
  float sigma=min(2.15f,.38f+F*q.size/z),intensity=q.al*expf(-.23f*z)*min(1.f,z*.82f);
  int rr=ceilf(2.6f*sigma);
  for(int j=max(0,int(yy)-rr);j<=min(h-1,int(yy)+rr);j++)for(int k=max(0,int(u)-rr);k<=min(w-1,int(u)+rr);k++){
   int i=j*w+k;if(z>=depth[i])continue;
   float l=(k-u)*(k-u)+(j-yy)*(j-yy);
   pixels[i]=pixels[i]+V{.54,.89,.96}*(intensity*expf(-.5f*l/(sigma*sigma)));
  }
 }
 for(int i=0;i<w*h;i++){auto c=pixels[i];bytes[i*3]=255*sqrtf(sat(c.x));bytes[i*3+1]=255*sqrtf(sat(c.y));bytes[i*3+2]=255*sqrtf(sat(c.z));}
 fwrite(bytes.data(),1,bytes.size(),stdout);
}
int main(int argc,char**argv){
 if(argc<6)return 2;
 dll=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);if(!dll){fprintf(stderr,"%s\n",dlerror());return 2;}
 dev=fn<void*(*)(const char*)>("rtcNewDevice")("threads=5");
 isect=fn<void(*)(void*,Hit*,void*)>("rtcIntersect1");
 shot=atoi(argv[2]);w=atoi(argv[3]);h=atoi(argv[4]);int only=atoi(argv[5]);
 boat.load("robot.bin");ice.load(shot?"ice1.bin":"ice0.bin");
 pixels.resize(w*h);depth.resize(w*h);bytes.resize(w*h*3);
 ifstream path(shot?"shot1.txt":"shot0.txt");double t,t0;V r;vector<pair<double,V>> poses;
 while(path>>t>>r.x>>r.y>>r.z)poses.push_back({t,r});
 if(poses.empty())return 7;t0=poses.front().first;
 mt19937 gen(19);uniform_real_distribution<float> u(0,1);
 for(int k=0;k<62000;k++)snow.push_back({{poses.front().second.x-13+u(gen)*53,-14+u(gen)*28,-32+u(gen)*27},.0007f+.0028f*u(gen),.035f+.38f*powf(u(gen),3)});
 for(int i=0;i<poses.size();i++)if(only<0||i==only){clockt=poses[i].first-t0;rpos=poses[i].second;render(i/float(poses.size()-1));}
}
