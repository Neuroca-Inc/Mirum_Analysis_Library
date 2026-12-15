#pragma once

#include "imgui.h"
#include "implot.h"
#include "transport/ring.hpp"
#include "live_signal.hpp"
#include <nlohmann/json.hpp>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <utility>

namespace nx::monitor {
using Json = nlohmann::json;
using Ring = nexus::Ring;
using Record = nexus::Record;
using Signal = std::pair<std::string,std::string>;
using Signals = std::vector<Signal>;
using namespace ImGui;

inline const ImVec4 mint(0.42f,0.88f,0.75f,1),
                    sky(0.49f,0.73f,0.98f,1),
                    amber(1,0.74f,0.47f,1),
                    lilac(0.76f,0.68f,1,1),
                    muted(0.59f,0.66f,0.69f,1);
inline const ImVec4 palette[] = {mint,sky,amber,lilac};
inline constexpr const char* feeds[] = {
    "telemetry","bus","maps","pulses","motor","aperture","ute","chat",
    "events","motor_traces","keyboard_output_events","ute_input_stream","utd_events"
};
inline constexpr const char* per_tick[] = {"telemetry","bus","maps","pulses","motor","aperture","ute"};

inline std::string human(std::string field) {
    static const std::map<std::string,std::string> aliases = {
        {"avg_weight","Mean W"}, {"sie_gate","SIE gate"}, {"b1_z","B1 z"},
        {"sie_runtime_valence_01","SIE runtime valence"}, {"sie_valence_01","SIE valence"},
        {"sie_v2_cached_valence_01","SIE v2 cached valence"}, {"sie_v2_valence_01","SIE v2 valence"},
        {"ute_text_count","UTE text count"}, {"ute_in_count","UTE in count"},
        {"vt_unique","VT unique"}, {"tick_s","Tick duration"}, {"active_s","Active time"},
        {"wall_s","Elapsed time"}, {"wall_time_s","Wall time"}, {"osc_phase_rad","Oscillator phase"},
        {"field_elapsed_s","Field elapsed"}, {"ute","UTE"}, {"count","Count"}
    };
    auto it = aliases.find(field);
    if (it != aliases.end()) return it->second;
    std::replace(field.begin(),field.end(),'_',' ');
    if (!field.empty() && field[0]>='a' && field[0]<='z') field[0] -= 'a'-'A';
    return field;
}
inline std::string num(double val,int digits=6) {
    if (!std::isfinite(val)) return "-";
    char buf[48]; std::snprintf(buf,sizeof(buf),"%.*g",digits,val);
    return buf;
}
inline std::string atom(const Json& row,const char* key) {
    auto i = row.find(key);
    if (i==row.end() || i->is_null()) return "-";
    return i->is_string() ? i->get<std::string>() : i->dump();
}
inline void hint(const char* text) {
    if (IsItemHovered()) SetTooltip("%s",text);
}
inline void label(const char* what,const std::string& value,ImVec4 color=mint) {
    TextColored(muted,"%s",what);
    SameLine(0,6);
    TextColored(color,"%s",value.c_str());
}
inline Signals initial_signals() {
    return {{"telemetry","active_synapses"},{"telemetry","pulse_spikes"},
            {"telemetry","connectome_entropy"},{"telemetry","sie_gate"},
            {"bus","live"},{"aperture","occlusion_level"}};
}

struct Page {
    bool follow = true;
    uint64_t cursor = 0, loaded = 0;
    Json row;
    std::string raw;
    int64_t tick = -1;

    bool read(Ring* r, bool decode=true) {
        if (!r || !r->head()) {
            TextColored(muted,"Waiting for a record");
            return false;
        }
        const auto end = r->head();
        auto begin = std::min(end,std::max<uint64_t>(1,r->raw_oldest()));
        if (follow || !cursor) cursor=end;
        if (cursor < begin) {
            TextColored(amber,"That record has left the ring.");
            cursor=begin;
        }
        Checkbox("Latest",&follow); SameLine();
        if (ArrowButton("##back",ImGuiDir_Left) && cursor>begin) { --cursor; follow=false; }
        SameLine();
        if (ArrowButton("##forward",ImGuiDir_Right) && cursor<end) { ++cursor; follow=false; }
        SameLine();
        SetNextItemWidth(std::min(224.f, GetContentRegionAvail().x*0.42f));
        if (SliderScalar("##record",ImGuiDataType_U64,&cursor,&begin,&end,"Record %llu")) follow=false;
        if (follow) cursor=end;
        if (loaded!=cursor) {
            Record rec;
            if (!r->read(cursor,rec)) {
                TextColored(amber,"Payload unavailable in the byte ring. Choose a newer record or use the journal.");
                return false;
            }
            raw=std::move(rec.json);
            row=decode ? Json::parse(raw,nullptr,false) : Json();
            tick=rec.tick;
            loaded=cursor;
        }
        SameLine();
        TextColored(mint,"Tick %lld",(long long)tick);
        SameLine();
        if (SmallButton("Copy JSON")) SetClipboardText(raw.c_str());
        if (decode && !row.is_object()) {
            TextColored(amber,"The record is not a JSON object. Open Journal to see the raw line.");
            return false;
        }
        return true;
    }
};

struct Panel {
    std::string path, problem;
    std::map<std::string,std::unique_ptr<Ring>> rings;
    std::map<std::string,Page> pages;
    std::map<Signal,Trace> traces;
    MapState maps;
    Signals selection=initial_signals();
    int horizon = 1, surface = 0, journal = 0;
    bool shade = true, focus_input = false;
    bool hovering = false;
    double retry = 0, note_until=0;
    std::string note;
    std::array<char,65537> message{};
    char query[80]{};
    std::string transcript;
    uint64_t last_chat=0;
    int64_t hover_tick=-1;

    Ring* ring(const std::string& name) {
        auto it=rings.find(name);
        return it==rings.end()? nullptr : it->second.get();
    }
    void open_streams() {
        if (path.empty() || GetTime()<retry || rings.size()==std::size(feeds)+1) return;
        retry=GetTime()+0.35;
        auto attach=[&](const char* name) {
            if (ring(name)) return;
            try { rings.emplace(name,std::make_unique<Ring>(path,name)); }
            catch (const std::exception& e) { problem=e.what(); }
        };
        for (auto f : feeds) attach(f);
        attach("commands");
    }

    void clock_strip() {
        Ring* telemetry=ring("telemetry");
        Record r;
        if (telemetry && telemetry->head() && telemetry->summary(telemetry->head(),r)) {
            bool wide=GetContentRegionAvail().x>850.f;
            label("Tick",std::to_string(r.tick));
            SameLine(0,16); label("Active",num(r.get("active_s"))+" s",sky);
            SameLine(0,16); label("Wall",num(r.get("wall_s"))+" s",sky);
            if (wide) SameLine(0,16);
            label("Work",num(r.get("work_phase")),sky);
            SameLine(0,16); label("Clock",num(r.get("clock_value")),sky);
            SameLine(0,16); label("Step",num(r.get("tick_s")*1000,4)+" ms",amber);
        } else {
            TextColored(muted,"Waiting for the first completed tick");
            if (!problem.empty()) hint(problem.c_str());
        }
        uint64_t drops=0;
        for (auto f : feeds) if (ring(f)) drops += ring(f)->dropped();
        if (drops) TextColored(amber,"%llu journal records lost. Check stream counts in Journal.",(unsigned long long)drops);
    }

    // Never decode the full raw pulse or observation payload to plot a line.
    // One sweep of retained numeric summaries initializes the plot. Thereafter
    // only newly published columns change, even at the far end of a long run.
    Trace& trace(const Signal& id,int pixels) {
        auto& t=traces[id];
        auto r=ring(id.first);
        if (!r) return t;
        static constexpr int spans[]={128,512,2048,8192,16384};
        uint64_t head=r->head();
        // Do not compress a short startup trace into one column merely
        // because a long time window was requested. Rebin at geometrically
        // spaced boundaries while the ring fills, then slide at fixed cost.
        const int limit=std::min(spans[horizon],int(r->capacity()));
        int span=std::min(limit,pixels);
        while (span<limit && uint64_t(span)<head) span=std::min(limit,span*2);
        t.begin(span,pixels,std::max<uint64_t>(1,r->oldest()),head);
        Record rec;
        for (auto s=t.seq+1;s<=head;++s) {
            if (!r->summary(s,rec)) t.sample(s,-1,NAN);
            else t.sample(s,rec.tick,rec.get(id.second));
        }
        return t;
    }
    void draw_trace(const Signal& id,int i,int pixels,float height) {
        auto& tr=trace(id,pixels);
        auto& v=tr.columns;
        ImVec4 color=palette[i%4];
        const auto name=human(id.second);
        TextColored(color,"%s",name.c_str());
        if (IsItemHovered()) SetTooltip("%s.%s",id.first.c_str(),id.second.c_str());
        if (v.empty()) {
            TextColored(muted,"No samples in this window");
            Dummy({0,height-GetTextLineHeightWithSpacing()});
            return;
        }
        auto r=ring(id.first);
        auto unit=r ? r->unit(id.second) : std::string{};
        SameLine(0,10);
        Text("%s",num(v.back().end,7).c_str());
        SameLine(0,6);
        TextColored(muted,"%s",unit.c_str());
        double lo=v.front().low,hi=v.front().high;
        for (const auto& b : v) { lo=std::min(lo,b.low); hi=std::max(hi,b.high); }
        double pad=hi==lo ? std::max(1e-6,std::abs(lo)*.06) : (hi-lo)*.10;
        if (lo==hi && !lo) pad=1;
        const double left=double(v.front().first)-.5,right=double(v.back().last)+.5;
        if (!ImPlot::BeginPlot("##stream",ImVec2(-1,height),ImPlotFlags_CanvasOnly|ImPlotFlags_NoInputs)) return;
        ImPlot::SetupAxes(nullptr,nullptr,ImPlotAxisFlags_NoTickMarks,ImPlotAxisFlags_NoTickMarks);
        ImPlot::SetupAxesLimits(left,right,lo-pad,hi+pad,ImPlotCond_Always);
        ImPlot::SetupFinish();
        auto dl=ImPlot::GetPlotDrawList();
        ImPlot::PushPlotClipRect();
        if (shade) {
            auto& episodes=trace({"ute","external_applied"},pixels);
            for (auto& b:episodes.columns) if (b.high>0 && b.last>=left && b.first<=right) {
                auto a=ImPlot::PlotToPixels(b.first-.5,hi+pad),z=ImPlot::PlotToPixels(b.last+.5,lo-pad);
                z.x=std::max(z.x,a.x+2);
                dl->AddRectFilled(a,z,IM_COL32(255,189,121,55));
            }
        }
        ImU32 ink=GetColorU32(color);
        // Read the bounded bucket deque directly through ImPlot's getter.
        // Gaps are drawn manually so a broken subscription never appears
        // as a straight segment connecting two unrelated observations.
        bool continuous=std::none_of(v.begin(),v.end(),[](const auto& b){ return b.gap; });
        if (continuous && v.size()>1) {
            ImPlot::SetNextLineStyle(color,1.5f);
            ImPlot::PlotLineG("##trace",[](int item,void* data) {
                auto& b=(*static_cast<std::deque<Bucket>*>(data))[item];
                return ImPlotPoint(b.first+.5*(b.last-b.first),b.end);
            },&v,int(v.size()));
        }
        ImVec2 prev{};
        bool initial=true;
        const bool over=ImPlot::IsPlotHovered();
        int64_t focus=over ? int64_t(std::llround(ImPlot::GetPlotMousePos().x)) : hover_tick;
        if (over) { hover_tick=focus; hovering=true; }
        for (const auto& b:v) {
            // One point per horizontal column. The vertical stroke preserves
            // both extrema even when an impulse immediately falls back.
            double x=b.first+.5*(b.last-b.first);
            auto p=ImPlot::PlotToPixels(x,b.end);
            if (initial || b.gap) dl->AddCircleFilled(p,1.8f,ink);
            else if (!continuous) dl->AddLine(prev,p,ink,1.5f);
            if (b.high>b.low) dl->AddLine(ImPlot::PlotToPixels(x,b.high),ImPlot::PlotToPixels(x,b.low),ink,1.2f);
            prev=p;
            initial=false;
            if (focus>=b.first && focus<=b.last) {
                dl->AddLine(ImPlot::PlotToPixels(x,hi+pad),ImPlot::PlotToPixels(x,lo-pad),IM_COL32(216,229,235,103));
                dl->AddCircleFilled(p,3.5f,ink);
                if (over) {
                    if (b.first==b.last) SetTooltip("Tick %lld\n%s   %.10g",(long long)b.first,name.c_str(),b.end);
                    else SetTooltip("Ticks %lld - %lld\nMinimum   %.10g\nMaximum   %.10g\nLast   %.10g",
                         (long long)b.first,(long long)b.last,b.low,b.high,b.end);
                }
            }
        }
        ImPlot::PopPlotClipRect();
        ImPlot::EndPlot();
    }

    void picker() {
        if (Button("Signals")) OpenPopup("Choose signals");
        if (!BeginPopup("Choose signals")) return;
        SetNextItemWidth(220);
        InputTextWithHint("##find","Filter by stream or field",query,sizeof(query));
        SameLine(); if (SmallButton("Reset")) selection=initial_signals();
        SameLine(); if (SmallButton("Clear")) selection.clear();
        BeginChild("##signal_list",ImVec2(400, std::min(425.f,GetIO().DisplaySize.y*.5f)));
        for (auto f : per_tick) {
            auto r=ring(f);
            if (!r) continue;
            PushID(f);
            SeparatorText(human(f).c_str());
            for (auto& k:r->fields()) {
                Signal id{f,k};
                auto label=std::string(f)+"."+k;
                if (*query && label.find(query)==std::string::npos) continue;
                auto it=std::find(selection.begin(),selection.end(),id);
                bool chosen=it!=selection.end();
                if (Checkbox(k.c_str(),&chosen)) {
                    if (chosen) selection.push_back(id);
                    else selection.erase(it);
                }
                SameLine(); TextColored(muted,"%s",r->unit(k).c_str());
            }
            PopID();
        }
        EndChild();
        EndPopup();
    }
    void charts(const char* feed=nullptr) {
        Signals other;
        if (!feed) {
            picker(); SameLine();
        } else if (auto r=ring(feed)) {
            for (auto& k:r->fields()) other.emplace_back(feed,k);
        }
        const auto& keys=feed?other:selection;
        SetNextItemWidth(135);
        Combo("##horizon",&horizon,"128 ticks\0" "512 ticks\0" "2,048 ticks\0" "8,192 ticks\0" "16,384 ticks\0");
        SameLine();
        Checkbox("Mark input",&shade);
        hint("Amber shading marks buckets with external input applied by UTE, for the available UTE window.");
        SameLine();
        TextColored(muted,"Completed ticks   /   %zu signals",keys.size());
        if (feed) {
            auto& p=pages[feed];
            if (p.read(ring(feed),false)) {
                if (TreeNode("Raw record")) { raw_box(p.raw); TreePop(); }
            }
        }
        if (keys.empty()) { TextColored(muted,"Choose signals to plot."); return; }
        float area=GetContentRegionAvail().x;
        int cols=area>=730?2:1;
        int rows=std::min(3,(int(keys.size())+cols-1)/cols);
        const auto& style=GetStyle();
        float per_row=(GetContentRegionAvail().y-style.ItemSpacing.y)/rows;
        float height=std::clamp(per_row-GetTextLineHeightWithSpacing()-2*style.CellPadding.y-3.f,125.f,252.f);
        const int pixels=std::max(32,int((area/cols-96.f)*GetIO().DisplayFramebufferScale.x));
        if (!hovering) hover_tick=-1;
        hovering=false;
        if (BeginTable("##plots",cols,ImGuiTableFlags_SizingStretchSame|ImGuiTableFlags_PadOuterX)) {
            for (size_t i=0;i<keys.size();++i) {
                TableNextColumn();
                if (!IsRectVisible(ImVec2(GetContentRegionAvail().x,height+GetTextLineHeightWithSpacing()))) {
                    Dummy(ImVec2(0,height+GetTextLineHeightWithSpacing()));
                    continue;
                }
                PushID(int(i));
                draw_trace(keys[i],int(i),pixels,height);
                PopID();
            }
            EndTable();
        }
    }
    void bus() {
        auto& p=pages["bus"];
        if (!p.read(ring("bus"))) return;
        const auto& row=p.row;
        auto it=row.find("observations");
        if (it==row.end() || !it->is_array()) { TextColored(muted,"No observation batch."); return; }
        label("Observations",std::to_string(it->size()));
        for (auto k:{"waiting","live","surprise","signal"}) {
            SameLine(0,18);
            auto e=row.find(k);
            label(human(k).c_str(),e!=row.end() && e->is_number()?num(e->get<double>()):"-",sky);
        }
        std::array<int,9> count{};
        std::vector<int> ids;
        for (size_t j=0;j<it->size();++j) {
            const auto& o=(*it)[j];
            if (!o.is_object()) continue;
            int k=o.value("surface",-1);
            if (k>=0 && k<9) ++count[k];
            if (!surface || k==surface-1) ids.push_back(int(j));
        }
        float h=std::max(235.f,GetContentRegionAvail().y);
        const auto flags=ImGuiTableFlags_RowBg|ImGuiTableFlags_ScrollY|ImGuiTableFlags_BordersInnerH;
        PushStyleVar(ImGuiStyleVar_CellPadding,ImVec2(4.f,5.f));
        if (BeginTable("##cursor",5,flags,ImVec2(306,h))) {
            TableSetupScrollFreeze(0,1);
            TableSetupColumn("Map",ImGuiTableColumnFlags_WidthFixed,86);
            for (auto k:{"N","Seq","ADC","SIE"}) TableSetupColumn(k);
            TableHeadersRow();
            for (int k=-1;k<9;++k) {
                TableNextRow(); TableNextColumn();
                if (Selectable(k<0?"All maps":surfaces[k],k+1==surface,ImGuiSelectableFlags_SpanAllColumns)) surface=k+1;
                TableNextColumn(); Text("%d",k<0?int(it->size()):count[k]);
                for (auto key:{"seq","adc","sie"}) {
                    TableNextColumn();
                    auto a=row.find(key);
                    if (k>=0 && a!=row.end() && a->is_array() && a->size()>size_t(k)) {
                        auto& cell=(*a)[k];
                        bool lag=row.contains("seq") && row["seq"].size()>size_t(k) && cell!=row["seq"][k];
                        TextColored(lag?amber:muted,"%s",cell.dump().c_str());
                        if (IsItemHovered()) SetTooltip("%s  %s",key,cell.dump().c_str());
                    }
                }
            }
            EndTable();
        }
        PopStyleVar();
        SameLine();
        const char* fields[]={"surface","kind","seq","walker","node","w","affinity","hop","source",
                             "origin","born","previous","value","flux","increment","level"};
        if (BeginTable("##walkers",int(std::size(fields)),flags|ImGuiTableFlags_ScrollX|ImGuiTableFlags_Resizable,ImVec2(-1,h))) {
            TableSetupScrollFreeze(1,1);
            for (auto key:fields) TableSetupColumn(key,ImGuiTableColumnFlags_WidthFixed,
                (!std::strcmp(key,"surface") || !std::strcmp(key,"kind")) ? 94.f : 75.f);
            TableHeadersRow();
            ImGuiListClipper rows;
            rows.Begin(int(ids.size()));
            while (rows.Step()) for (int j=rows.DisplayStart;j<rows.DisplayEnd;++j) {
                const auto& obs=(*it)[ids[j]];
                TableNextRow();
                for (auto key:fields) {
                    if (!TableNextColumn()) continue;
                    auto it2=obs.find(key);
                    if (it2==obs.end()) continue;
                    if (!std::strcmp(key,"surface")) {
                        int k=obs.value(key,-1);
                        if (k>=0 && k<9) TextColored(palette[k%4],"%s",surfaces[k]);
                    } else if (it2->is_number_float()) Text("%.5g",it2->get<double>());
                    else TextUnformatted(atom(obs,key).c_str());
                    if (IsItemHovered()) SetTooltip("%s   %s",key,atom(obs,key).c_str());
                }
            }
            EndTable();
        }
    }

    void refresh_maps() {
        Ring* r=ring("maps");
        if (!r || maps.seq>=r->head()) return;
        const auto start=std::chrono::steady_clock::now();
        uint64_t end=r->head(), first=r->raw_oldest();
        if (maps.seq+1<first) {
            maps.reset(maps.population,maps.offset,true);
            maps.seq=first-1;
        }
        Record sample;
        while (maps.seq<end) {
            if (std::chrono::steady_clock::now()-start>std::chrono::milliseconds(6)) break;
            if (!r->read(++maps.seq,sample)) {
                if (maps.tick>=0) maps.reset(maps.population,maps.offset,true);
                maps.partial=true;
                continue;
            }
            auto row=Json::parse(sample.json,nullptr,false);
            if (!row.is_object() || !row.contains("n") || !row.contains("changes")
                 || !row.contains("retention") || row["retention"].size()!=9) {
                maps.reset(maps.population,maps.offset,true);
                continue;
            }
            const auto n=row["n"].get<int>();
            if (n<=0) continue;
            bool fresh=row.value("snapshot",false);
            if (fresh || n!=maps.population) maps.reset(n,maps.offset,!fresh && (maps.partial || maps.seq!=1));
            maps.tick=sample.tick;
            if (maps.since<0) maps.since=maps.tick;
            for (int k=0;k<9;++k) maps.retention[k]=row["retention"][k].get<double>();
            for (auto& c:row["changes"]) {
                if (c.is_array() && c.size()==4)
                    maps.update(c[0].get<int>(),c[1].get<int>(),c[2].get<double>(),c[3].get<int64_t>());
            }
        }
    }
    void map_view() {
        if (maps.tick<0 || !maps.size) { TextColored(muted,"Waiting for map changes"); return; }
        label("Tick",std::to_string(maps.tick));
        SameLine(0,18);
        label("Nodes",std::to_string(maps.offset)+" - "+std::to_string(maps.offset+maps.size-1));
        SameLine(0,18); TextColored(mint,"Positive");
        SameLine(); TextColored(amber,"Negative");
        SameLine(); TextColored(muted,"Peak magnitude per column");
        if (maps.population>MapState::page_size) {
            int page=maps.offset/MapState::page_size;
            SetNextItemWidth(224);
            if (SliderInt("Node page",&page,0,(maps.population-1)/MapState::page_size)) {
                maps.reset(maps.population,page*MapState::page_size,true);
                maps.seq=0;
                return;
            }
        }
        if (maps.partial) TextColored(amber,"Partial view from tick %lld. Earlier map updates left the ring.",(long long)maps.since);
        if (ring("maps") && ring("maps")->head()>maps.seq+2)
            TextColored(muted,"Reading retained updates (%llu batches left)",(unsigned long long)(ring("maps")->head()-maps.seq));
        TextColored(muted,"Surface"); SameLine(124); TextColored(muted,"Node index"); SameLine(GetWindowWidth()-91.f); TextColored(muted,"Peak |x|");
        // Horizontal position is neuron index, not an invented spatial embedding.
        // Each signed strip has its own scale. Hover yields the actual source node.
        float h=std::clamp(GetContentRegionAvail().y/9.f-GetStyle().ItemSpacing.y,21.f,46.f);
        int width=std::max(16,int(GetContentRegionAvail().x)-220);
        std::vector<double> values(width);
        std::vector<int> nodes(width);
        for (int k=0;k<9;++k) {
            const auto& state=maps.cells[k];
            std::fill(values.begin(),values.end(),0.);
            std::fill(nodes.begin(),nodes.end(),-1);
            double peak=0;
            for (int i=0;i<maps.size;++i) {
                auto value=state[i].read(maps.retention[k],maps.tick);
                if (!std::isfinite(value)) continue;
                int px=i*width/maps.size;
                if (nodes[px]<0 || std::abs(value)>std::abs(values[px])) {
                    nodes[px]=i;
                    values[px]=value;
                    peak=std::max(peak,std::abs(value));
                }
            }
            PushID(k);
            TextUnformatted(surfaces[k]); SameLine(124);
            ImVec2 at=GetCursorScreenPos();
            InvisibleButton("##map",ImVec2(float(width),h));
            auto dl=GetWindowDrawList();
            dl->AddRectFilled(at,{at.x+width,at.y+h},IM_COL32(32,42,49,255),3.f);
            for (int px=0;px<width;++px) if (nodes[px]>=0) {
                double fraction=peak>0 ? std::abs(values[px])/peak : 0;
                auto color=values[px]<0?amber:mint;
                color.w=float(0.06+0.94*std::sqrt(fraction));
                float x2=at.x+px+1;
                if (maps.size<width) x2=at.x+(nodes[px]+1)*width/maps.size;
                dl->AddRectFilled({at.x+px,at.y},{x2,at.y+h},GetColorU32(color));
            }
            if (IsItemHovered()) {
                int x=std::clamp(int(GetMousePos().x-at.x),0,width-1);
                int i=maps.size<width ? ((x+1)*maps.size-1)/width : nodes[x];
                if (i>=0 && state[i].when>=0) {
                    auto& c=state[i];
                    SetTooltip("%s   /   node %d\nValue at tick %lld   %.12g\nLast write at %lld   %.12g\nRetention per tick   %.12g",
                        surfaces[k],maps.offset+i,(long long)maps.tick,c.read(maps.retention[k],maps.tick),
                        (long long)c.when,c.value,maps.retention[k]);
                } else SetTooltip("No observed write at this location");
            }
            SameLine(); Text("%s",num(peak,5).c_str());
            PopID();
        }
    }
    void raw_box(const std::string& raw) {
        // Wrap in bounded slices to avoid ImGui indexing an enormous one-line
        // journal. Copy JSON always uses the complete unsplit original bytes.
        BeginChild("##raw",ImVec2(-1,std::max(185.f,GetContentRegionAvail().y)),ImGuiChildFlags_Borders,ImGuiWindowFlags_HorizontalScrollbar);
        constexpr int stride=128;
        ImGuiListClipper clip;
        clip.Begin(int((raw.size()+stride-1)/stride));
        auto boundary=[&](size_t pos){
            pos=std::min(pos,raw.size());
            while (pos && pos<raw.size() && ((raw[pos]&0xc0)==0x80)) --pos;
            return raw.data()+pos;
        };
        while (clip.Step()) for (int i=clip.DisplayStart;i<clip.DisplayEnd;++i)
            TextUnformatted(boundary(i*stride),boundary((i+1)*stride));
        EndChild();
    }

    void records() {
        SetNextItemWidth(230);
        if (BeginCombo("##feed",feeds[journal])) {
            for (size_t i=0;i<std::size(feeds);++i)
                if (Selectable(feeds[i],journal==int(i))) journal=int(i);
            EndCombo();
        }
        auto feed=feeds[journal];
        auto r=ring(feed);
        if (!r) { TextColored(muted,"Waiting for the %s ring",feed); return; }
        SameLine();
        auto ack=r->acknowledged();
        label("Written",std::to_string(ack-std::min(ack,r->dropped())));
        SameLine(0,16); label("Lost",std::to_string(r->dropped()),r->dropped()?amber:mint);
        SameLine(0,16); label("Capacity",std::to_string(r->capacity()));
        auto& p=pages[std::string("raw_")+feed];
        PushID(feed);
        if (p.read(r,false)) raw_box(p.raw);
        PopID();
    }
    void messages() {
        auto r=ring("chat");
        if (!r || !r->head()) {
            TextColored(muted,"Waiting for an input or keyboard event");
            return;
        }
        auto end=r->head(), first=std::min(end,r->raw_oldest());
        if (last_chat!=end) {
            last_chat=end;
            transcript.clear();
            Record rec;
            auto start=end>=512?std::max(first,end-511):first;
            for (auto s=start;s<=end;++s) {
                if (!r->read(s,rec)) continue;
                auto j=Json::parse(rec.json,nullptr,false);
                if (j.is_object() && j.value("role","")=="model") transcript+=j.value("text","");
            }
        }
        TextColored(muted,"Keyboard output   /   last 512 transcript events");
        if (!transcript.empty()) {
            SameLine(); if (SmallButton("Copy text")) SetClipboardText(transcript.c_str());
        }
        BeginChild("##output",ImVec2(-1,82),ImGuiChildFlags_Borders);
        if (transcript.empty()) TextColored(muted,"No keyboard output in this window");
        else TextWrapped("%s",transcript.c_str());
        EndChild();
        TextColored(muted,"Transcript   /   newest first");
        const auto flags=ImGuiTableFlags_ScrollY|ImGuiTableFlags_RowBg|ImGuiTableFlags_BordersInnerH|ImGuiTableFlags_Resizable;
        if (!BeginTable("##chat",6,flags,ImVec2(-1,std::max(160.f,GetContentRegionAvail().y)))) return;
        TableSetupScrollFreeze(0,1);
        for (auto title:{"Tick","Role","Kind","Accepted","Rejected"}) TableSetupColumn(title,ImGuiTableColumnFlags_WidthFixed,78);
        TableSetupColumn("Text"); TableHeadersRow();
        ImGuiListClipper rows;
        rows.Begin(int(end-first+1));
        Record rec;
        while (rows.Step()) for (int i=rows.DisplayStart;i<rows.DisplayEnd;++i) {
            TableNextRow(); TableNextColumn();
            if (!r->read(end-i,rec)) { TextColored(muted,"Expired"); continue; }
            auto row=Json::parse(rec.json,nullptr,false);
            if (!row.is_object()) { TextColored(muted,"Unreadable"); continue; }
            Text("%lld",(long long)rec.tick); TableNextColumn();
            std::string role=atom(row,"role");
            TextColored(role=="user"?sky:mint,"%s",role.c_str());
            for (auto key:{"kind","accepted","rejected"}) { TableNextColumn(); TextUnformatted(atom(row,key).c_str()); }
            TableNextColumn();
            auto text=atom(row,"text");
            auto flat=text;
            std::replace(flat.begin(),flat.end(),'\n',' ');
            std::replace(flat.begin(),flat.end(),'\r',' ');
            TextUnformatted(flat.c_str());
            if (IsItemHovered()) {
                if (IsMouseClicked(ImGuiMouseButton_Left)) SetClipboardText(text.c_str());
                BeginTooltip(); PushTextWrapPos(480.f);
                TextColored(muted,"Click to copy text   /   trace %s",atom(row,"motor_trace_id").c_str());
                TextUnformatted(text.c_str(),text.c_str()+std::min<size_t>(text.size(),2048));
                PopTextWrapPos(); EndTooltip();
            }
        }
        EndTable();
    }

    void composer(bool interactive) {
        auto r=ring("commands");
        if (!interactive) { TextColored(muted,"Input is controlled by the experiment schedule."); return; }
        bool disabled=!r || r->sealed();
        BeginDisabled(disabled);
        bool feedback=GetTime()<note_until;
        SetNextItemWidth(std::max(80.f,GetContentRegionAvail().x-(feedback?320.f:114.f)));
        if (focus_input) { SetKeyboardFocusHere(); focus_input=false; }
        auto enter=InputTextWithHint("##message","Send a message at a tick boundary",message.data(),message.size(),ImGuiInputTextFlags_EnterReturnsTrue);
        SameLine();
        BeginDisabled(!message[0]);
        bool send=Button("Send",{90,0});
        EndDisabled();
        if ((enter||send) && !disabled && message[0]) {
            auto payload=Json{{"op","text"},{"text",message.data()}}.dump(-1,' ',false,Json::error_handler_t::replace);
            if (r->send(payload)) {
                note="Queued for delivery";
                message[0]='\0';
                focus_input=true;
            } else note="Channel busy. Retry.";
            note_until=GetTime()+2.5;
        }
        EndDisabled();
        if (feedback) { SameLine(); TextColored(muted,"%s",note.c_str()); }
    }

    inline static constexpr const char* views[]={"Plots","Walker bus","Void maps","Pulses","Motor","Aperture","UTE","Messages","Journal"};
    int select_tab=-1;
    void draw(bool interactive) {
        open_streams();
        refresh_maps();
        clock_strip();
        float room=std::max(145.f,GetContentRegionAvail().y-GetFrameHeightWithSpacing()-4.f);
        BeginChild("##monitor",{0,room},0,ImGuiWindowFlags_NoScrollbar|ImGuiWindowFlags_NoScrollWithMouse);
        if (BeginTabBar("##views",ImGuiTabBarFlags_FittingPolicyScroll)) {
            for (int i=0;i<int(std::size(views));++i) {
                if (!BeginTabItem(views[i],nullptr,i==select_tab?ImGuiTabItemFlags_SetSelected:0)) continue;
                if (select_tab==i) select_tab=-1;
                PushID(i);
                BeginChild("##feed",{0,0});
                switch (i) {
                case 0: charts(); break;
                case 1: bus(); break;
                case 2: map_view(); break;
                case 3: charts("pulses"); break;
                case 4: charts("motor"); break;
                case 5: charts("aperture"); break;
                case 6: charts("ute"); break;
                case 7: messages(); break;
                case 8: records(); break;
                }
                EndChild(); PopID();
                EndTabItem();
            }
            EndTabBar();
        }
        EndChild();
        composer(interactive);
    }
};
} // namespace nx::monitor

namespace nx {
struct Live {
    monitor::Panel panel;
    void release_if_inactive(const std::string& active) {
        if (panel.path.empty() || panel.path==active) return;
        // Unmap the previous session even when the Live page is hidden.
        // Carry only display preferences across runs, never data or text.
        auto keys=std::move(panel.selection);
        int horizon=panel.horizon;
        bool shade=panel.shade;
        panel=monitor::Panel{};
        panel.selection=std::move(keys);
        panel.horizon=horizon;
        panel.shade=shade;
    }
    void draw(const std::string& dir, bool interactive) {
        release_if_inactive(dir);
        panel.path=dir;
        if (dir.empty()) {
            ImGui::TextDisabled("Select a running session to monitor its streams.");
            return;
        }
        panel.draw(interactive);
    }
};
} // namespace nx
