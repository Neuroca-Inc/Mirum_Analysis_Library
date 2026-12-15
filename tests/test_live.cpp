// Use an empty scratch directory outside the application. This executable
// writes only synthetic transport rows and never imports a runtime or study.
#include "live.hpp"
#include <cassert>
#include <iostream>
#include <filesystem>
#include <cmath>
using namespace nx::monitor;

static void publish(const std::string& dir) {
    Ring cmd(dir,"commands",true,12);
    for (auto name:feeds) {
        std::string feed(name);
        Ring r(dir,feed,true,12);
        auto fields=r.fields();
        std::vector<double> values(fields.size());
        for (int t=0;t<192;++t) {
            Json row={{"tick",t}};
            for (size_t i=0;i<fields.size();++i) {
                auto& k=fields[i];
                double v=.5+.2*std::sin(t*.2+i)+.12*std::cos(.61*t+i*1.7);
                if (k=="active_synapses") v=1500+std::floor(7*t+30*v);
                if (k=="pulse_spikes") v=t==55?54:std::floor(6*v);
                if (k=="active_s" || k=="wall_s") v=t*.015;
                if (k=="work_phase" || k=="clock_value") v=t*.020;
                if (k=="tick_s") v=.015;
                if (k=="external_applied") v=(t>=18 && t<=25)?1:0;
                if (k=="live") v=std::floor(v*25);
                if (k=="occlusion_level") v=std::floor(v*4);
                values[i]=v;
                row[k]=v;
            }
            if (feed=="bus") {
                row["observations"]=Json::array();
                row["waiting"]=0;
                row["live"]=9;
                for (int k=0;k<9;++k) {
                    for (auto q:{"adc","seq","sie"}) row[q].push_back(t+1);
                    row["observations"].push_back({{"surface",k},{"kind","region_stat"},{"seq",t},
                        {"walker",k},{"node",k+3},{"hop",1},{"source",k},{"w",.3},{"affinity",.75}});
                }
            } else if (feed=="maps") {
                row["n"]=128;
                row["changes"]=Json::array();
                for (int k=0;k<9;++k) {
                    row["retention"].push_back(k==5?.99:std::pow(2.,-1./200));
                    row["changes"].push_back({k,(k+t)%128,std::sin(t*k*.1),t});
                }
            } else if (feed=="chat") {
                row["role"]=t%2?"model":"user";
                row["text"]=t%2?"q":"sample\ninput";
                row["kind"]=t%2?"keyboard":"scheduled";
            }
            if (!r.publish(t,row.dump(),values.data(),fields.size())) std::abort();
            r.acknowledge(r.head());
        }
    }
}

static void math_tests() {
    Trace trace;
    trace.begin(512,51,1,512);
    for (int tick=0;tick<512;++tick)
        trace.sample(tick+1,tick,tick==126 ? 1e6 : tick==125 ? -1e6 : 1);
    assert(trace.columns.size()<=51);
    assert(trace.columns[12].high==1e6 && trace.columns[12].low==-1e6);
    assert(trace.columns[12].end==1);
    for (int tick=512;tick<200000;++tick) {
        trace.sample(tick+1,tick,tick*1.);
        assert(trace.columns.size()<=51);
    }
    trace.begin(512,51,199990,200000);
    assert(trace.columns.front().first_seq>=199990);
    trace.sample(200001,200000,NAN);
    trace.sample(200002,200001,.01);
    assert(trace.columns.back().gap);
    Cell c{3.,12};
    assert(std::abs(c.read(std::pow(2.,-1./200.),212)-1.5)<1e-12);
    assert(std::abs(c.read(.99,112)-3*std::pow(.99,100))<1e-12);
    assert(std::isnan(c.read(.99,10)));
}

int main(int argc, char** argv) {
    math_tests();
    if (argc!=3) return 2;
    const std::string mode=argv[1],dir=argv[2];
    if (mode!="--attach") publish(dir);
    if (mode=="--publish") return 0;
    ImGui::CreateContext();
    ImPlot::CreateContext();
    auto& io=ImGui::GetIO();
    io.IniFilename=nullptr;
    unsigned char* pixels=nullptr;
    int w,h;
    io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
    nx::Live live;
    auto frame=[&](){
        ImGui::NewFrame();
        ImGui::SetNextWindowPos({0,0});
        ImGui::SetNextWindowSize(io.DisplaySize);
        ImGui::Begin("View",nullptr,ImGuiWindowFlags_NoDecoration);
        live.draw(dir,true);
        ImGui::End();
        ImGui::Render();
        assert(ImGui::GetDrawData()->TotalVtxCount>60);
    };
    for (auto sz:{ImVec2{830,480},ImVec2{1190,720}}) {
        io.DisplaySize=sz;
        frame();
        for (int i=0;i<9;++i) {
            live.panel.select_tab=i;
            for (int j=0;j<5;++j) frame();
            assert(live.panel.select_tab==-1);
        }
    }
    if (mode!="--attach") {
        assert(live.panel.maps.tick==191);
        assert(live.panel.maps.cells[4][67].when==191);
        assert(live.panel.pages["bus"].row["observations"].size()==9);
        assert(live.panel.transcript.size()==96);
        assert(live.panel.traces.at({"telemetry","pulse_spikes"}).seq==192);
        // Drive the actual input field. The only side effect must be one
        // complete UTF-8 command in the private reverse ring.
        live.panel.focus_input=true;
        frame(); frame(); frame();
        io.AddInputCharactersUTF8("hello Nexus");
        frame();
        io.AddKeyEvent(ImGuiKey_Enter,true); frame();
        io.AddKeyEvent(ImGuiKey_Enter,false); frame();
        frame();
        auto channel=live.panel.ring("commands");
        Record command;
        assert(channel && channel->head()==1 && channel->read(1,command));
        const auto msg=Json::parse(command.json);
        assert(msg.at("op")=="text" && msg.at("text")=="hello Nexus");
        assert(live.panel.message[0]==0);
    }
    std::cout<<"Live checks passed. Map tick "<<live.panel.maps.tick<<", "<<live.panel.rings.size()<<" attached streams.\n";
    auto chosen=live.panel.selection;
    live.release_if_inactive("");
    assert(live.panel.rings.empty() && live.panel.pages.empty() && live.panel.traces.empty());
    assert(live.panel.maps.tick==-1 && live.panel.selection==chosen);
    ImPlot::DestroyContext();
    ImGui::DestroyContext();
}
