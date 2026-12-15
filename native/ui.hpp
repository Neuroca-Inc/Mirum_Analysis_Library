#pragma once
#include "imgui.h"
#include "imgui_stdlib.h"
#include "implot.h"
#include <nlohmann/json.hpp>
#include <filesystem>
#include <map>
#include <set>
#include <string>
#include <array>
#include <iomanip>
#include <sstream>
#include <fstream>
#include <iostream>
#include <algorithm>
#include <fcntl.h>
#include <unistd.h>
#include <cstring>
#include <cmath>
#include <cerrno>

namespace desk {
using namespace ImGui;
using std::string;
using std::to_string;
using json=nlohmann::json;
namespace fs=std::filesystem;
inline const json empty=json::object();
inline ImVec4 rgb(int x) {return {float(x>>16)/255,float((x>>8)&255)/255,float(x&255)/255,1};}
inline ImVec4 paper=rgb(0x111921),panel=rgb(0x16212c),line=rgb(0x293a48),muted=rgb(0x9eb1bf),ink=rgb(0xe3ecf0),
    mint=rgb(0x6ce1be),sky=rgb(0x7dbbfa),amber=rgb(0xffbd79),red=rgb(0xfa9388),bg=rgb(0x0c1219);
inline ImFont *body, *bold, *large, *small;
inline unsigned logo=0;

inline const json& at(const json& j,const string& k) {
    auto it=j.find(k);return it==j.end()||it->is_null()?empty:*it;
}
inline string str(const json& j,const string& k,const string& def=""){
    auto it=j.find(k);if(it==j.end()||it->is_null())return def;
    return it->is_string()?it->get<string>():it->dump();
}
inline string brief(const string& v,size_t n=50){
    if(v.size()<=n)return v;
    while(n>0 && (v[n]&0xC0)==0x80)--n;
    return v.substr(0,n)+"…";
}
inline string base(const string& path){return fs::path(path).filename().string();}
inline string lower(string v){for(char& c:v)c=std::tolower((unsigned char)c);return v;}
inline string pretty(const json& j){return j.dump(2,' ',false,json::error_handler_t::replace);}
inline void color(ImVec4 col,const string& x){TextColored(col,"%s",x.c_str());}
inline void dim(const string& x){color(muted,x);}
inline void wrap(const string& x){PushTextWrapPos(0);TextUnformatted(x.c_str());PopTextWrapPos();}
inline void gap(float h=4){Dummy({0,h});}
inline void head(const string& s){PushFont(bold);TextUnformatted(s.c_str());PopFont();}
inline void cap(const string& s){PushFont(small);color(muted,s);PopFont();}
inline float avail(){return GetContentRegionAvail().x;}
inline void tip(const string& s){if(IsItemHovered(ImGuiHoveredFlags_DelayShort)) SetTooltip("%s",s.c_str());}
inline void copy(const string& s){if(SmallButton("Copy"))SetClipboardText(s.c_str());}
inline bool primary(const char* txt,float w=0){
    PushStyleColor(ImGuiCol_Button,mint);PushStyleColor(ImGuiCol_ButtonHovered,rgb(0x97f0d6));
    PushStyleColor(ImGuiCol_ButtonActive,rgb(0x55c4a8));PushStyleColor(ImGuiCol_Text,rgb(0x09261c));
    PushFont(bold);bool b=Button(txt,{w,34});PopFont();PopStyleColor(4);return b;
}
inline bool input(const char* name,string& v,const char* placeholder="",float w=-1){
    PushID(name);if(*name!='#')dim(name);SetNextItemWidth(w);
    auto b=InputTextWithHint("##v",placeholder,&v);PopID();return b;
}
inline bool pick(const char* label,string& v,const std::vector<string>& choices, float w=-1){
    PushID(label);bool changed=false;if(*label!='#')dim(label);SetNextItemWidth(w);
    if(BeginCombo("##choice",v.empty()?"Select…":v.c_str())){
        for(auto& a:choices){if(Selectable(a.c_str(),v==a)){v=a;changed=true;}}
        EndCombo();
    }PopID();return changed;
}
inline void style(){
    auto& s=GetStyle();s.WindowPadding={16,14};s.ChildRounding=8;s.FrameRounding=5;
    s.FramePadding={10,7};s.ItemSpacing={10,8};s.ItemInnerSpacing={8,6};
    s.CellPadding={8,6};s.ScrollbarSize=11;s.GrabRounding=5;s.PopupRounding=6;s.TabRounding=4;
    s.WindowBorderSize=0;s.ChildBorderSize=1;s.WindowMenuButtonPosition=ImGuiDir_None;
    auto& c=s.Colors;
    c[ImGuiCol_Text]=ink;c[ImGuiCol_TextDisabled]=muted;c[ImGuiCol_WindowBg]=bg;c[ImGuiCol_ChildBg]=paper;
    c[ImGuiCol_PopupBg]=panel;c[ImGuiCol_Border]=line;c[ImGuiCol_Separator]=line;
    c[ImGuiCol_FrameBg]=rgb(0x202f3d);c[ImGuiCol_FrameBgHovered]=rgb(0x283f51);
    c[ImGuiCol_FrameBgActive]=rgb(0x274153);c[ImGuiCol_CheckMark]=mint;
    c[ImGuiCol_Button]=rgb(0x233645);c[ImGuiCol_ButtonHovered]=rgb(0x304b60);c[ImGuiCol_ButtonActive]=rgb(0x34566a);
    c[ImGuiCol_Header]=rgb(0x1d403e);c[ImGuiCol_HeaderHovered]=rgb(0x243b48);c[ImGuiCol_HeaderActive]=rgb(0x24534f);
    c[ImGuiCol_Tab]=panel;c[ImGuiCol_TabSelected]=rgb(0x26514c);c[ImGuiCol_TabHovered]=rgb(0x31596b);
    c[ImGuiCol_TableHeaderBg]=panel;c[ImGuiCol_TableBorderLight]=line;c[ImGuiCol_TableBorderStrong]=line;
    c[ImGuiCol_ScrollbarGrab]=rgb(0x364959);c[ImGuiCol_ScrollbarBg]=bg;
    c[ImGuiCol_TitleBgActive]=panel;
}
struct Rpc {
    std::map<string,json> data;
    std::set<string> waiting;
    std::map<string,json> next;
    string in,out,error,notice;
    bool lost=false;
    double showUntil=0;
    Rpc(){
        for(int fd:{0,1})fcntl(fd,F_SETFL,fcntl(fd,F_GETFL)|O_NONBLOCK);
    }
    void info(const string& s){notice=s;showUntil=GetTime()+8;error.clear();}
    const json& get(const string& tag)const{auto i=data.find(tag);return i==data.end()?empty:i->second;}
    bool request(const string& tag,json args=json::object()){
        if(waiting.count(tag)){
            static const std::set<string> reads={"detail","germ","germs","browse","preview","search","row","sources","source_read","transcript"};
            if(reads.count(tag))next[tag]=std::move(args);
            return false;
        }
        args["action"]=tag;
        if(out.size()>16*1024*1024){error="Request queue full";return false;}
        out+=args.dump()+"\n";waiting.insert(tag);return true;
    }
    template<class F> void pump(F receive){
        if(!out.empty()){
            auto n=write(1,out.data(),out.size());
            if(n>0)out.erase(0,n);else if(errno!=EAGAIN&&errno!=EINTR)lost=true;
        }
        char bytes[65536];
        for(int i=0;i<96;++i){
            auto n=read(0,bytes,sizeof(bytes));
            if(n<=0){if(n==0||(errno!=EAGAIN&&errno!=EINTR))lost=true;break;}
            in.append(bytes,n);
        }
        size_t pos;
        while((pos=in.find('\n'))!=string::npos){
            auto msg=json::parse(in.begin(),in.begin()+pos,nullptr,false);in.erase(0,pos+1);
            if(msg.is_discarded()){error="Malformed reply";continue;}
            auto tag=str(msg,"action");waiting.erase(tag);
            if(auto it=next.find(tag);it!=next.end()){request(tag,std::move(it->second));next.erase(it);continue;}
            if(msg.contains("error")){error=str(msg,"error");continue;}
            data[tag]=std::move(msg["data"]);receive(tag,data[tag]);
        }
    }
};

inline bool pane(const char* id,float width=0,float height=0){
    return BeginChild(id,{width,height},ImGuiChildFlags_Borders);
}
inline void box(const string& label,const string& val,ImVec4 col=mint){
    BeginGroup();cap(label);PushFont(bold);color(col,val);PopFont();EndGroup();
}
inline int pager(const json& j,int size){
    int pos=j.value("offset",0),n=j.value("total",0),next=-1;
    BeginDisabled(!pos);if(SmallButton("Back"))next=std::max(0,pos-size);EndDisabled();
    SameLine();dim(n?to_string(pos+1)+"–"+to_string(std::min(n,pos+size))+" of "+to_string(n):"0 results");
    SameLine();BeginDisabled(pos+size>=n);if(SmallButton("Next"))next=pos+size;EndDisabled();return next;
}
inline void pairline(const string& k,const string& v){
    if(v.empty())return;dim(k);wrap(v);
}
inline void grid(const json& rows,const json& fields){
    int count=std::min<int>(40,fields.size());
    if(count>0 && BeginTable("values",count,ImGuiTableFlags_ScrollX|ImGuiTableFlags_ScrollY|ImGuiTableFlags_RowBg|ImGuiTableFlags_BordersInnerV|ImGuiTableFlags_Resizable,ImVec2(0,0))){
        TableSetupScrollFreeze(1,1);
        for(int i=0;i<count;i++)TableSetupColumn(fields[i].get<string>().c_str(),ImGuiTableColumnFlags_WidthFixed,150);
        TableHeadersRow();
        for(auto& r:rows){TableNextRow();for(int i=0;i<count;i++){TableSetColumnIndex(i);string v=r[i].is_string()?r[i].get<string>():r[i].dump();TextUnformatted(v.c_str());tip(v);}}
        EndTable();
    }
}
}
