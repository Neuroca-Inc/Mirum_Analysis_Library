#pragma once
#include "ui.hpp"
#include "live.hpp"

namespace desk {
enum Page { Start, Live, Runs, Germs, Experiments, Register, Analysis, Sources, Results, Files, PageCount };
inline const char *titles[]={"Run setup","Live monitor","Jobs & recordings","Germs","Experiments","Register","Analysis","Original tools","Reports & charts","Files"};
inline const char *descs[]={"Configure a birth, replay a Germ or resume an Engram.","Observe the current session and send input at tick boundaries.","Open recordings, inspect job receipts and manage the queue.","Browse genetic identities, saved boundaries and associated reports.","Run matched conditions against a common baseline.","Trace experiments from their question through raw outputs and individual checks.","Select an instrument and a closed recording or table.","Inspect and run the pinned source catalog.","Inspect a result, plot a table or open a full interactive dashboard.","Browse the workspace and registered inputs."};

struct Arm {
    string label,runtime,settings="{}";
    std::vector<std::pair<int,string>> messages;
};
struct Form {
    string name="mirum",surname="native",clock="native",runtime,label;
    long long seed=0;
    int ticks=1000,neurons=1000,walkers=1200,k=12,hops=3,every=100,keep=10,hz=10,mb=48;
    bool paused=false;
    json params() const {
        return {{"name",name},{"surname",surname},{"seed",seed},{"ticks",ticks},{"neurons",neurons},{"walkers",walkers},
            {"k",k},{"hops",hops},{"every",every},{"keep",keep},{"clock",clock},{"hz",hz},{"size_mb",mb},{"paused",paused}};
    }
    void load(const json& p){
        name=str(p,"name",name);surname=str(p,"surname",surname);clock=str(p,"clock",clock);
        seed=p.value("seed",seed);ticks=p.value("ticks",ticks);neurons=p.value("neurons",neurons);
        walkers=p.value("walkers",walkers);k=p.value("k",k);hops=p.value("hops",hops);
        every=p.value("every",every);keep=p.value("keep",keep);hz=p.value("hz",hz);mb=p.value("size_mb",mb);
    }
    void field(const char* title,int& n){
        TableNextColumn();dim(title);SetNextItemWidth(-1);PushID(title);InputInt("##v",&n,0,0);PopID();
    }
    void birth(){
        if(BeginTable("identity",3)){
            TableNextColumn();input("Name",name);TableNextColumn();input("Surname",surname);
            TableNextColumn();dim("Seed");SetNextItemWidth(-1);InputScalar("##seed",ImGuiDataType_S64,&seed);EndTable();
        }
        if(BeginTable("genome",4)){
            field("Neurons",neurons);field("Walkers",walkers);field("Initial k",k);field("Hops",hops);EndTable();
        }
        if(SmallButton("Use 1.2 per neuron")) walkers=(int)std::clamp(std::round(1.2*neurons),9.,10000000.);
        SameLine();TextDisabled("%.3g walkers / neuron",walkers/(double)std::max(1,neurons));
    }
    void length(bool restoring=false){
        if(BeginTable("duration",3)){
            field("Ticks to run",ticks);field("Save interval",every);field("Keep saves",keep);
            field("Pace (Hz)",hz);field("Ring budget (MiB)",mb);
            TableNextColumn();if(restoring){dim("Clock");color(mint,"From Engram");}else pick("Clock",clock,{"native","work","wall"});EndTable();
        }
        if(!restoring&&clock!="native")wrap("A supported field clock drives modulation. On stock rc.2 these are comparison coordinates.");
    }
};

struct App {
    Rpc rpc;
    nx::Live live;
    Page page=Start,back=Start;
    string target,chosenPath,sourcePath,previewPath;
    Form run,exp;
    std::vector<string> runtimes;
    string mode="New birth",origin,initial;
    int initialTick=0;
    std::map<string,string> metadata;
    std::vector<Arm> arms={{"Quiet"},{"Input","", "{}",{{0,""}}}};
    string seeds="0",planPath;
    bool compare=true;
    int jobOffset=0;
    string jobQuery,jobId,lookup,germId,searchQ,regKind="Experiment",regExp,regRecord,regPackage,regPath;
    string editKey="Finding",editValue;
    string analysisFilter,tool="run",sourceQuery,original,args="[]",bindings="{}";
    std::map<string,std::map<string,string>> values;
    std::map<string,std::map<string,bool>> flags;
    double nextPoll=0;
    bool closing=false;
    string entryPath,fileFilter;
    string smokeLive;
    void init(){
        rpc.request("init");rpc.request("status");rpc.request("germs",{{"filters",json::object()}});search();
        rpc.request("browse",{{"path",""}});rpc.request("sources");
    }
    void go(Page p){
        page=p;
        if(p==Germs)germList();
        if(p==Register)search();
        if(p==Files)rpc.request("browse",{{"path",chosenPath}});
    }
    void fail(const std::exception& e){rpc.error=e.what();}
    void receive(const string& tag,const json& j){
        if(tag=="init"){
            runtimes=j["runtimes"].get<std::vector<string>>();
            if(!runtimes.empty())run.runtime=exp.runtime=runtimes[0];
            for(auto& entry:j["tools"])for(auto& f:entry["fields"])
                values[str(entry,"id")][str(f,"key")]=str(f,"default");
        }else if(tag=="run"||tag=="analysis"||tag=="source_tool"||tag=="experiment"){
            jobId=j["ids"][0].get<string>();
            rpc.info("Queued "+to_string(j["ids"].size())+" job(s)");
            rpc.request("detail",{{"id",jobId}});
            jobOffset=0;jobQuery.clear();if(tag=="run"&&!at(rpc.get("status"),"active").size())go(Live);else go(Runs);
            nextPoll=0;
        }else if(tag=="create"){
            origin=str(j,"path");mode="Replay Germ";rpc.info("Germ saved. Replay is selected.");germList();
        }else if(tag=="refresh"){germList();if(!germId.empty())rpc.request("germ",{{"id",germId}});rpc.info("Index refreshed");}
        else if(tag=="edit"||tag=="row"){editValue=str(j,editKey);if(tag=="edit"){rpc.data["row"]=j;search(rpc.get("search").value("offset",0));rpc.info("Register updated");}}
        else if(tag=="import"){rpc.info("Register imported");search();}
        else if(tag=="export"||tag=="save_plan"){
            if(tag=="save_plan")planPath=str(j,"path");else regPath=str(j,"path");
            rpc.info("Saved "+base(str(j,"path")));
        }else if(tag=="load_plan"){try{loadPlan(j);rpc.info("Plan loaded");}catch(const std::exception& e){fail(e);}}
        else if(tag=="browse"){chosenPath=str(j,"path");entryPath=chosenPath;}
        else if(tag=="preview"){
            if(j.contains("items")){rpc.data["browse"]=j;chosenPath=entryPath=str(j,"path");page=Files;}
            else previewPath=str(j,"path");
        }
    }
    void pump(){
        rpc.pump([this](auto& t,auto& j){receive(t,j);});
        if(GetTime()>=nextPoll){
            rpc.request("status",{{"offset",jobOffset},{"query",jobQuery}});nextPoll=GetTime()+0.7;
            if((page==Runs||page==Live)&&!jobId.empty()){
                auto state=str(rpc.get("detail"),"state");
                if(state=="running"||state=="queued"||state=="paused"||state=="stopping")rpc.request("detail",{{"id",jobId}});
            }
        }
    }
    void browse(const string& name){
        target=name;back=page;fileFilter.clear();go(Files);
    }
    void useFile(const string& p){
        if(target=="origin")origin=p;
        else if(target=="source")sourcePath=p;
        else if(target=="register")regPath=p;
        else if(target=="plan")planPath=p;
        else if(target=="result"){preview(p);target.clear();return;}
        else if(target.empty()){sourcePath=p;go(Analysis);return;}
        else values[tool][target]=p;
        target.clear();go(back);
    }
    void path(const char* caption,string& dest,const string& which){
        PushID(caption);dim(caption);SetNextItemWidth(-94);InputTextWithHint("##path","Workspace path or registered input",&dest);
        SameLine();if(Button("Browse",{84,0}))browse(which);PopID();
    }
    void preview(const string& p,string x="",string y="",int offset=0){
        previewPath=p;go(Results);
        rpc.request("preview",{{"path",p},{"x",x},{"y",y},{"offset",offset},{"width",std::max(120,(int)GetIO().DisplaySize.x-320)}});
    }
    void open(const string& p){rpc.request("open",{{"path",p}});}
    void runtimeChooser(string& current){
        if(runtimes.empty()){color(amber,"No runtime selected");wrap("Start with --runtime pointing to the external Mirum folder.");}
        else {pick("Runtime",current,runtimes);tip(current);}
    }
    void notes(){
        if(CollapsingHeader("Question & methods")){
            for(auto k:{"Goal","Reasoning","Methods","Changed variable","Control","Previous experiment","Next experiment"}){
                dim(k);string label="##"+string(k);
                InputTextMultiline(label.c_str(),&metadata[k],{-1,58});
            }
        }
    }
    json meta(){json j=json::object();for(auto& [k,v]:metadata)if(!v.empty())j[k]=v;return j;}
    void setup(){
        float w=avail();
        pane("config",w*0.6f);
        head("Session");runtimeChooser(run.runtime);
        if(BeginTable("entry",2)){
            TableNextColumn();pick("Start from",mode,{"New birth","Replay Germ","Continue Engram"});
            TableNextColumn();input("Run label",run.label,"Optional");EndTable();
        }
        if(mode=="New birth"){
            Separator();head("Germ");run.birth();gap(2);
            BeginDisabled(run.runtime.empty());
            if(Button("Save Germ"))rpc.request("create",{{"runtime",run.runtime},{"params",run.params()}});
            SameLine();if(Button("Spawn Germ"))rpc.request("create",{{"runtime",run.runtime},{"params",run.params()},{"spawn",true}});
            tip("Keep these settings and draw a fresh 32-bit seed from the OS.");
            EndDisabled();
        }else{
            path(mode=="Replay Germ"?"Germ, Engram or recording":"Engram or recording",origin,"origin");
            if(Button("Choose from Germs"))go(Germs);
            dim(mode=="Replay Germ"?"Birth settings come from the selected Germ.":"The selected boundary supplies state, clock and pending input.");
        }
        Separator();head("Timing & retention");run.length(mode=="Continue Engram");gap(2);notes();EndChild();SameLine();
        pane("launch");
        head("First input");
        dim("Leave empty for a quiet run.");
        InputTextMultiline("##text",&initial,{-1,118});
        SetNextItemWidth(140);InputInt("Tick offset",&initialTick,1,10);
        Checkbox("Start paused for chat",&run.paused);
        gap();Separator();gap();
        head("Launch summary");
        gap();
        box("DURATION",to_string(run.ticks)+" ticks");SameLine(0,34);box("CLOCK",mode=="Continue Engram"?"saved":run.clock,sky);gap();
        box("CHECKPOINTS","Every "+to_string(run.every)+" ticks",ink);SameLine(0,24);box("HISTORY",to_string(run.mb)+" MiB",ink);gap();
        if(mode=="New birth") {Text("%d neurons   /   %d walkers",run.neurons,run.walkers);gap();}
        wrap("Settings lock at launch. Messages enter through the UTE at a tick boundary.");
        gap(9);
        BeginDisabled(run.runtime.empty()||(mode!="New birth"&&origin.empty())||rpc.waiting.count("run"));
        if(primary("Start run",-1)){
            auto p=run.params();
            if(!initial.empty())p["schedule"]=json::array({{{"tick",initialTick},{"text",initial}}});
            json req={{"label",run.label},{"runtime",run.runtime},{"params",p},{"metadata",meta()}};
            if(mode!="New birth")req[mode=="Replay Germ"?"birth":"resume"]=origin;
            rpc.request("run",req);
        }EndDisabled();
        if(Button("Design a comparison",{-1,32})){exp=run;exp.paused=false;seeds=to_string(run.seed);go(Experiments);}
        EndChild();
    }
    void controls(const json& j){
        string state=str(j,"state"),id=str(j,"id");
        auto send=[&](string op){rpc.request("control",{{"op",op},{"id",id}});nextPoll=0;};
        if(state=="queued"){if(Button("Cancel queued job"))send("cancel");}
        if(state=="paused"||state=="running"){
            if(str(j,"kind")=="run"){
                if(Button(state=="paused"?"Resume":"Pause"))send(state=="paused"?"resume":"pause");
                SameLine();
            }
            if(Button(str(j,"kind")=="run"?"Stop & save":"Stop job"))send("stop");
        }
    }
    void monitor(){
        auto& a=at(rpc.get("status"),"active");
        auto& state=at(a,"live");string dir=str(state,"directory");
        if(!smokeLive.empty())dir=smokeLive;
        if(dir.empty()){
            pane("standby");head(a.empty()?"No active run":str(a,"label"));
            dim(a.empty()?"Choose a Germ or configure a new run.":"Waiting for shared memory or the current analysis to finish.");
            if(primary("Run setup"))go(Start);SameLine();if(Button("Jobs & recordings"))go(Runs);
            if(!rpc.get("detail").empty()){
                auto& cur=rpc.get("detail");Separator();wrap(str(cur,"label")+"   /   "+str(cur,"state"));wrap(str(cur,"error"));if(!str(cur,"run").empty()){if(Button("Browse journals")){chosenPath=str(cur,"run");target.clear();go(Files);}SameLine();if(Button("Analyze run")){sourcePath=str(cur,"run");go(Analysis);}}
            }EndChild();return;
        }
        PushFont(bold);color(mint,brief(str(a,"label","Session"),35));PopFont();SameLine();dim(str(a,"state"));SameLine();
        controls(a);SameLine();dim("Field clock    "+str(state,"field_mode","starting"));
        live.draw(dir,!a.contains("experiment"));
    }
    void jobs(){
        float left=std::clamp(avail()*0.35f,295.f,460.f);pane("jobs",left);
        if(input("##job",jobQuery,"Search jobs")){jobOffset=0;nextPoll=0;}
        auto& stat=rpc.get("status");int to=pager(stat,40);if(to>=0){jobOffset=to;nextPoll=0;}
        Separator();
        for(auto& j:at(stat,"jobs")){
            string id=str(j,"id"),state=str(j,"state");PushID(id.c_str());
            if(Selectable(brief(str(j,"label"),34).c_str(),jobId==id)){jobId=id;rpc.request("detail",{{"id",id}});}
            color(state=="completed"?mint:state=="failed"?red:sky,state);SameLine();dim(id.substr(0,15));Separator();PopID();
        }
        EndChild();SameLine();pane("jobdetail");
        auto& j=rpc.get("detail");
        if(j.empty())wrap("Select a job to see its configuration, recording, diagnostics and reports.");
        else{
            head(str(j,"label"));dim(str(j,"id"));controls(j);
            if(!str(j,"error").empty()){PushStyleColor(ImGuiCol_Text,red);wrap(str(j,"error"));PopStyleColor();}
            if(str(j,"kind")=="run"){
                if(Button("Analyze")){sourcePath=str(j,"run");go(Analysis);}SameLine();
                if(Button("Replay")){origin=str(j,"run");mode="Replay Germ";run.runtime=str(j,"runtime",run.runtime);go(Start);}SameLine();
                if(Button("Continue")){origin=str(j,"run");mode="Continue Engram";run.runtime=str(j,"runtime",run.runtime);go(Start);}
                if(Button("Transcript"))rpc.request("transcript",{{"id",str(j,"id")}});SameLine();if(Button("Recording files")){chosenPath=str(j,"run");target.clear();go(Files);}SameLine();
                if(Button("Live monitor"))go(Live);
            }
            auto& messages=rpc.get("transcript");
            if(!str(messages,"id").empty() && str(messages,"id")==str(j,"id")){
                if(TreeNodeEx("Messages",ImGuiTreeNodeFlags_DefaultOpen)){
                    int pos=pager(messages,50);if(pos>=0)rpc.request("transcript",{{"id",str(j,"id")},{"offset",pos}});
                    for(auto& m:at(messages,"rows")){
                        color(str(m,"role")=="user"?sky:mint, str(m,"role")+"    /    tick "+str(m,"tick"));
                        wrap(str(m,"text"));
                    }
                    TreePop();
                }
            }
            if(Button("View register")){regExp=str(j,"register_id",str(j,"experiment",str(j,"id")));regKind="All";regRecord=regPackage=searchQ="";go(Register);}
            SameLine();if(Button("Open folder"))open(str(j,"folder"));
            if(!str(j,"stdout").empty()&&CollapsingHeader("Output",ImGuiTreeNodeFlags_DefaultOpen))wrap(str(j,"stdout"));
            if(!str(j,"stderr").empty()&&CollapsingHeader("Diagnostics"))wrap(str(j,"stderr"));
            for(auto& f:at(j,"files")){
                auto file=str(f,"name"),p=str(j,"folder")+"/"+file;PushID(file.c_str());
                if(fs::path(file).extension()==".html"){if(Button("Open"))open(p);SameLine();}
                if(Selectable(brief(file,68).c_str()))preview(p);tip(file);PopID();
            }
            if(CollapsingHeader("Job receipt",ImGuiTreeNodeFlags_DefaultOpen)){
                json receipt=j;for(auto k:{"stderr","stdout","files"})receipt.erase(k);
                string s=pretty(receipt);copy(s);wrap(brief(s,65536));
            }
        }EndChild();
    }
    void germList(int offset=0){rpc.request("germs",{{"filters",{{"query",lookup},{"offset",offset}}}});}
    void germPage(){
        pane("germ index",avail()*0.33f);head("Saved Germs");
        if(input("##q",lookup,"Name, ID or seed"))germList();
        if(Button("Refresh"))rpc.request("refresh");SameLine();if(Button("New Germ")){mode="New birth";go(Start);}
        auto& index=rpc.get("germs");int to=pager(index,50);if(to>=0)germList(to);Separator();
        if(at(index,"items").empty())wrap("Save a Germ in Run setup or add a recording directory with --input.");
        for(auto& g:at(index,"items")){
            string id=str(g,"id");PushID(id.c_str());
            if(Selectable(brief(str(g,"name"),28).c_str(),germId==id)){germId=id;rpc.request("germ",{{"id",id}});}
            tip(str(g,"name"));dim(brief(id,14)+"    "+str(g,"run_count")+" runs");Separator();PopID();
        }EndChild();SameLine();pane("history");
        auto& g=rpc.get("germ");
        if(g.empty()){head("Run history");wrap("Select a Germ to inspect its birth configuration, Engrams and reports.");}
        else{
            color(mint,str(g,"name"));dim(brief(str(g,"id"),54));SameLine();copy(str(g,"id"));
            auto birth=str(g,"germ_path");if(birth.empty())birth=str(g,"path");
            if(Button("Replay from birth")){origin=birth;mode="Replay Germ";go(Start);}
            SameLine();BeginDisabled(str(g,"latest_engram").empty());
            if(Button("Continue latest")){origin=str(g,"latest_engram");mode="Continue Engram";go(Start);}EndDisabled();
            if(CollapsingHeader("Germ JSON"))wrap(pretty(at(g,"germ")));
            Separator();head("Sessions & reports");
            if(g.value("run_count",0)>50){
                int off=g.value("offset",0);
                if(off>0&&Button("Earlier page"))rpc.request("germ",{{"id",germId},{"offset",off-50}});
                if(off+50<g.value("run_count",0)&&Button("Next page"))rpc.request("germ",{{"id",germId},{"offset",off+50}});
            }
            for(auto& r:at(g,"runs")){
                string p=str(r,"path");PushID(p.c_str());wrap(p);
                dim("Ticks   "+str(r,"ticks","—")+"      Next   "+str(r,"next_tick","—"));
                if(Button("Analyze run")){sourcePath=p;go(Analysis);}SameLine();
                if(Button("Browse run")){chosenPath=fs::path(p).extension()==".h5"?fs::path(p).parent_path().string():p;target.clear();go(Files);}
                if(!at(r,"sessions").empty()&&TreeNode("Session history")){wrap(pretty(r["sessions"]));TreePop();}
                for(auto& e:at(r,"engrams")){
                    string file=str(e,"path");PushID(file.c_str());
                    if(SmallButton("Continue")){mode="Continue Engram";origin=file;go(Start);}
                    SameLine();if(SmallButton("Inspect"))preview(file);SameLine();dim("Engram   /   tick "+str(e,"tick"));tip(file);PopID();
                }
                for(auto& report:at(r,"reports")){
                    auto file=str(report,"path");PushID(file.c_str());
                    if(SmallButton("Report")){
                        auto result=str(report,"result");
                        preview(result.empty()?file:result);
                    }SameLine();if(SmallButton("Open"))open(file);SameLine();color(sky,str(report,"name"));PopID();
                }
                Separator();PopID();
            }
        }EndChild();
    }
    json plan(){
        json j={{"params",exp.params()},{"label",exp.label},{"seeds",json::array()},{"arms",json::array()},
                {"compare",compare},{"runtime",exp.runtime},{"metadata",meta()}};
        string text=seeds;std::replace(text.begin(),text.end(),',',' ');std::istringstream in(text);
        string tok;
        while(in>>tok){
            size_t n=0;long long value=std::stoll(tok,&n);
            if(n!=tok.size()||value<0||value>4294967295LL)throw std::runtime_error("Use integer seeds from 0 through 4294967295");
            j["seeds"].push_back(value);
        }
        for(auto& a:arms){
            json schedule=json::array();
            for(auto& [tick,msg]:a.messages){if(msg.empty())throw std::runtime_error("Enter text or remove the empty message");schedule.push_back({{"tick",tick},{"text",msg}});}
            auto overrides=json::parse(a.settings);
            if(!overrides.is_object())throw std::runtime_error("Overrides must be a settings object");
            j["arms"].push_back({{"label",a.label},{"runtime",a.runtime},{"schedule",schedule},{"settings",overrides}});
        }
        return j;
    }
    void loadPlan(const json& j){
        if(!j.contains("arms")||!j.at("arms").is_array()||j["arms"].size()>8||j["arms"].empty())throw std::runtime_error("Invalid experiment plan");
        Form f;f.load(j.at("params"));f.label=str(j,"label");f.runtime=str(j,"runtime",exp.runtime);
        string newSeeds;for(auto& s:j.at("seeds")){if(!s.is_number_integer())throw std::runtime_error("Invalid seed");newSeeds+=(newSeeds.empty()?"":", ")+s.dump();}
        std::vector<Arm> incoming;
        for(auto& a:j["arms"]){
            Arm arm;arm.label=a.at("label").get<string>();arm.runtime=str(a,"runtime");arm.settings=at(a,"settings").dump();
            for(auto& m:a.at("schedule"))arm.messages.emplace_back(m.at("tick").get<int>(),m.at("text").get<string>());
            incoming.push_back(arm);
        }
        auto notes=at(j,"metadata").get<std::map<string,string>>();bool paired=j.value("compare",true);
        metadata=notes;compare=paired;seeds=newSeeds;exp=f;arms=incoming;
    }
    void experiment(){
        pane("plan",avail()*0.45f);head("Shared configuration");input("Experiment",exp.label,"Experiment name");
        input("Seeds",seeds,"Comma-separated seeds");runtimeChooser(exp.runtime);
        exp.length();
        if(CollapsingHeader("Birth settings"))exp.birth();
        notes();gap();
        path("Plan JSON",planPath,"plan");
        if(Button("Save new plan"))try{rpc.request("save_plan",{{"plan",plan()}});}catch(const std::exception& e){fail(e);}
        SameLine();if(Button("Load plan"))rpc.request("load_plan",{{"path",planPath}});
        EndChild();SameLine();pane("arms");
        head("Conditions");Checkbox("Compare each condition to the baseline",&compare);
        if(primary("Queue experiment"))try{rpc.request("experiment",plan());}catch(const std::exception& e){fail(e);}
        SameLine();BeginDisabled(arms.size()>=8);if(Button("Add condition"))arms.push_back({"Condition "+to_string(arms.size()+1)});EndDisabled();
        for(size_t i=0;i<arms.size();i++){
            auto& a=arms[i];PushID((int)i);Separator();color(i==0?mint:sky,i?"Condition "+to_string(i+1):"Baseline");
            if(i){SameLine();if(SmallButton("Remove")){arms.erase(arms.begin()+i);PopID();break;}}
            input("##condition",a.label,"Name the condition");
            if(a.messages.empty())dim("Quiet throughout this condition.");
            for(size_t m=0;m<a.messages.size();m++){
                PushID((int)m);SetNextItemWidth(100);InputInt("Tick",&a.messages[m].first,0);
                SameLine();if(SmallButton("Remove message")){a.messages.erase(a.messages.begin()+m);PopID();break;}
                InputTextMultiline("##scheduled",&a.messages[m].second,{-1,56});PopID();
            }
            if(SmallButton("Add message"))a.messages.emplace_back(0,"");
            if(TreeNode("Runtime & settings")){
                auto options=runtimes;options.insert(options.begin(),"Shared runtime");string b=a.runtime.empty()?options[0]:a.runtime;
                if(pick("Runtime",b,options))a.runtime=b==options[0]?"":b;
                input("Overrides (JSON)",a.settings);dim("Example   {\"walkers\": 1200, \"clock\": \"work\"}");
                wrap("A change to birth settings or runtime creates a distinct Germ with the matched seed.");TreePop();
            }PopID();
        }EndChild();
    }
    void search(int offset=0){
        rpc.request("search",{{"filters",{{"kind",regKind},{"query",searchQ},{"experiment",regExp},{"record",regRecord},{"package",regPackage},{"offset",offset}}}});
    }
    void reg(){
        if(Button("Import / export"))OpenPopup("CSV register");
        if(BeginPopup("CSV register")){
            SetNextItemWidth(530);InputTextWithHint("##reg","Absolute CSV path",&regPath);
            if(Button("Browse")){CloseCurrentPopup();browse("register");}SameLine();
            if(Button("Import CSV")){rpc.request("import",{{"path",regPath}});CloseCurrentPopup();}SameLine();
            if(Button("Export to workspace")){rpc.request("export");CloseCurrentPopup();}EndPopup();
        }
        SameLine();if(pick("##type",regKind,{"All","Experiment","Run","Reanalysis","Check","File","Package"},160))search();
        SameLine();SetNextItemWidth(-166);bool enter=InputTextWithHint("##query","Search all register fields",&searchQ,ImGuiInputTextFlags_EnterReturnsTrue);
        SameLine();if(Button("Search")||enter)search();SameLine();if(Button("Reset")){regKind="Experiment";regExp=regRecord=regPackage=searchQ="";search();}
        if(!regExp.empty()||!regRecord.empty()||!regPackage.empty())color(sky,"Filter    "+regExp+"    "+regRecord+"    "+regPackage);
        pane("records",avail()*0.45f);auto& results=rpc.get("search");int next=pager(results,50);if(next>=0)search(next);Separator();
        if(at(results,"items").empty())wrap("No matching records. Import a CSV or run a study in this workspace.");
        auto& detail=rpc.get("row");
        for(auto& r:at(results,"items")){
            int id=r.value("id",-1);PushID(id);
            string kind=str(r,"Entry type"),name=str(r,"Experiment",str(r,"Experiment ID"));
            if(kind=="Check")name=str(r,"Check or analysis",name);
            else if(kind=="Package")name=str(r,"Package filename",name);
            else if(kind=="File")name=base(str(r,"Archive member path",str(r,"Evidence location",name)));
            else if(kind!="Experiment")name=str(r,"Run or scope",name);
            if(Selectable(brief(name.empty()?kind:name,43).c_str(),id==detail.value("id",-2)))rpc.request("row",{{"id",id}});
            tip(name);color(mint,brief(str(r,"Experiment ID",kind),21));SameLine();
            dim(brief(str(r,"Check status",str(r,"Status",kind)),22));Separator();PopID();
        }EndChild();SameLine();pane("record");
        if(detail.empty())wrap("Select an entry for its settings, findings, checks and evidence.");
        else{
            head(str(detail,"Entry type")+"    "+str(detail,"Experiment ID"));
            if(!str(detail,"Experiment ID").empty()&&SmallButton("Study records")){regExp=str(detail,"Experiment ID");regPackage=regRecord=searchQ="";regKind="All";search();}
            if(!str(detail,"Record ID").empty()){SameLine();if(SmallButton("Checks")){regRecord=str(detail,"Record ID");regExp=regPackage=searchQ="";regKind="Check";search();}}
            if(!str(detail,"Package ID").empty()){SameLine();if(SmallButton("Package")){regPackage=str(detail,"Package ID");regExp=regRecord=searchQ="";regKind="Package";search();}}
            auto url=str(detail,"Package link");
            if(!url.empty()){
                if(url.rfind("https://chatgpt.com/library?",0)==0&&Button("Open package"))open(url);
                if(Button("Copy package link"))SetClipboardText(url.c_str());
            }
            if(TreeNode("Edit notes")){
                if(pick("Field",editKey,{"Goal","Methods","Reasoning","Answered","Why","Finding","Limitations","Previous experiment","Next experiment","Run observation","Changed variable","Control"}))editValue=str(detail,editKey);
                InputTextMultiline("##edit",&editValue,{-1,115});
                if(Button("Save changes"))rpc.request("edit",{{"id",detail["id"]},{"changes",{{editKey,editValue}}}});TreePop();
            }
            Separator();std::set<string> shown={"id","Entry type","Experiment ID"};
            for(auto k:{"Experiment","Goal","Answered","Why","Finding","Check or analysis","Check status","Result","Run observation","Methods","Reasoning","Evidence location"}){
                pairline(k,str(detail,k));shown.insert(k);
            }
            for(auto& [k,v]:detail.items())if(!shown.count(k))pairline(k,str(detail,k));
        }
        EndChild();
    }
    void analyze(){
        pane("catalog",std::clamp(avail()*0.31f,243.f,370.f));
        const auto& entries=at(rpc.get("init"),"tools");
        head(to_string(entries.size())+" instruments");
        input("##filter",analysisFilter,"Search tools");
        string group="";const json* current=nullptr;
        for(auto& f:entries){
            auto id=str(f,"id");if(id==tool)current=&f;
            if(lower(str(f,"label")+" "+str(f,"group")+" "+id).find(lower(analysisFilter))==string::npos)continue;
            if(group!=str(f,"group")){group=str(f,"group");Separator();color(sky,group);}
            if(Selectable(str(f,"label").c_str(),tool==id,0,{0,24})){tool=id;current=&f;}
            tip(str(f,"description"));
        }EndChild();SameLine();pane("instrument");
        if(current){
            auto& t=*current;head(str(t,"label"));wrap(str(t,"description"));
            path(str(t,"input_label").c_str(),sourcePath,"source");
            if(primary("Run analysis")) {
                json p=json::object();
                for(auto& f:t["fields"]){
                    string key=str(f,"key");
                    if(str(f,"type")=="checkbox")p[key]=flags[tool][key];
                    else if(!values[tool][key].empty())p[key]=values[tool][key];
                }
                rpc.request("analysis",{{"tool",tool},{"source",sourcePath},{"params",p}});
            }
            SameLine();if(Button("Reset fields")){
                values[tool].clear();flags[tool].clear();
                for(auto& f:t["fields"])values[tool][str(f,"key")]=str(f,"default");
            }
            Separator();
            for(auto& f:t["fields"]){
                string key=str(f,"key"),label=str(f,"label")+(f.value("required",false)?" *":""),type=str(f,"type");
                auto& value=values[tool][key];PushID(key.c_str());
                if(type=="path")path(label.c_str(),value,key);
                else if(type=="checkbox")Checkbox(label.c_str(),&flags[tool][key]);
                else if(type=="select")pick(label.c_str(),value,f["options"].get<std::vector<string>>());
                else input(label.c_str(),value,str(f,"hint").c_str());
                if(f.contains("choices")){
                    if(TreeNode("Choose instruments")){
                        auto list=","+value+",";
                        int idx=0;
                        for(auto& opt:f["choices"]){
                            string v=opt.get<string>();bool sel=list.find(","+v+",")!=string::npos;
                            if(Checkbox(v.c_str(),&sel)){
                                if(sel)value+=(value.empty()?"":",")+v;
                                else{auto pos=list.find(","+v+",");list.erase(pos+1,v.size()+1);value=list.substr(1,list.size()-2);}
                            }
                            if(++idx%3!=0&&avail()>450)SameLine((idx%3)*155.f);
                        }
                        NewLine();TreePop();
                    }
                }PopID();
            }
        }
        EndChild();
    }
    void sources(){
        pane("source list",avail()*0.4f);
        SetNextItemWidth(-95);bool q=InputTextWithHint("##source","Find an original tool",&sourceQuery,ImGuiInputTextFlags_EnterReturnsTrue);
        SameLine();if(Button("Search")||q)rpc.request("sources",{{"query",sourceQuery}});
        auto& list=rpc.get("sources");int pos=pager(list,40);
        if(pos>=0)rpc.request("sources",{{"query",sourceQuery},{"offset",pos}});
        if(!list.empty() && at(list,"items").empty())
            wrap(sourceQuery.empty() ? "Place Nexus_Tools beside Nexus or set MIRUM_SOURCE_TOOLS before launch." : "No tools match this search.");
        for(auto& r:at(list,"items")){
            auto id=str(r,"file");PushID(id.c_str());
            if(Selectable(brief(base(id),34).c_str(),original==id)){original=id;rpc.request("source_read",{{"tool",id}});args="[]";bindings="{}";}
            tip(id);dim(brief(base(fs::path(id).parent_path().string()),35));Separator();PopID();
        }EndChild();SameLine();pane("source info");
        auto& obj=rpc.get("source_read");
        if(obj.empty()){head("Pinned source files");wrap("Select a file for its verified source, argument list and supported path bindings.");}
        else{
            wrap(original);
            if(CollapsingHeader("Source details"))wrap(pretty(at(obj,"info")));
            if(str(at(obj,"info"),"kind")=="code"){
                input("Arguments (JSON array)",args);input("Path bindings (JSON object)",bindings);
                if(primary("Queue original tool")){
                    try{rpc.request("source_tool",{{"tool",original},{"arguments",json::parse(args)},{"bindings",json::parse(bindings)}});}
                    catch(const std::exception& e){fail(e);}
                }
            }
            Separator();dim("Source preview   /   first 64 KiB");wrap(str(obj,"text"));
        }EndChild();
    }
    void files(){
        pane("file browser");if(!target.empty()){
            color(sky,"Choosing "+target);SameLine();if(SmallButton("Cancel")){target.clear();go(back);}
        }
        auto& folder=rpc.get("browse");
        if(Button("Roots"))rpc.request("browse");
        SameLine();if(Button("Up"))rpc.request("browse",{{"path",str(folder,"parent")}});
        SameLine();SetNextItemWidth(-65);
        bool enter=InputTextWithHint("##location","Workspace path",&entryPath,ImGuiInputTextFlags_EnterReturnsTrue);
        SameLine();if(Button("Go")||enter)rpc.request("browse",{{"path",entryPath}});
        if(!chosenPath.empty()){
            if(primary("Use this directory"))useFile(chosenPath);
            SameLine();if(Button("Open folder"))open(chosenPath);SameLine();
        }
        input("##filefilter",fileFilter,"Filter this folder");
        Separator();
        if(folder.value("total",0)>1000)dim("Showing the first 1,000 entries. Use the path field for other directories.");
        for(auto& f:at(folder,"items")){
            auto p=str(f,"path"),name=str(f,"name");
            if(lower(name).find(lower(fileFilter))==string::npos)continue;
            PushID(p.c_str());bool dir=f.value("directory",false);
            if(dir){
                if(SmallButton("Enter"))rpc.request("browse",{{"path",p}});
            }else{
                if(SmallButton("View"))preview(p);
            }
            SameLine();if(SmallButton("Use"))useFile(p);
            SameLine();if(Selectable(brief(name,94).c_str())){
                if(dir)rpc.request("browse",{{"path",p}});
                else if(!target.empty())useFile(p);else preview(p);
            }
            tip(p);PopID();
        }EndChild();
    }
    void reports(){
        pane("reports");
        path("Table, recording artifact or result",previewPath,"result");
        if(primary("Inspect"))preview(previewPath);SameLine();if(Button("Open locally"))open(previewPath);
        SameLine();if(Button("Chart editor"))open(str(rpc.get("init"),"charts"));
        SameLine();if(Button("Analyze file")){sourcePath=previewPath;go(Analysis);}
        auto& j=rpc.get("preview");
        if(!j.empty()&&str(j,"path")==previewPath){
            Separator();
            if(j.contains("fields")){
                auto fields=j["fields"].get<std::vector<string>>();string x=str(j,"x"),y=str(j,"y");
                auto xs=fields;xs.insert(xs.begin(),"#");
                TextUnformatted("X");SameLine();bool changed=pick("##x",x,xs,210);
                SameLine();TextUnformatted("Y");SameLine();changed|=pick("##y",y,fields,210);
                if(changed)preview(previewPath,x,y);
                auto& pts=at(j,"points");
                if(!pts.empty()){
                    if(ImPlot::BeginPlot("##report",{ -1, std::max(155.f,GetContentRegionAvail().y*0.52f)})){
                        ImPlot::SetupAxes(x.c_str(),y.c_str(),ImPlotAxisFlags_AutoFit,ImPlotAxisFlags_AutoFit);
                        std::vector<double> xval,yval;
                        for(auto& pt:pts){xval.push_back(pt[0].get<double>());yval.push_back(pt[1].get<double>());}
                        ImPlot::SetNextLineStyle(mint,1.75f);
                        ImPlot::PlotLine(y.c_str(),xval.data(),yval.data(),(int)xval.size());ImPlot::EndPlot();
                    }
                }
                int to=pager(j,50);if(to>=0)preview(previewPath,x,y,to);
                grid(j["rows"],j["fields"]);
            }else{
                int64_t pos=j.value("offset",int64_t(0)),sz=j.value("size",int64_t(0));
                if(sz>65536){
                    if(pos>0&&SmallButton("Previous 64 KiB"))preview(previewPath,"","",pos-65536);
                    SameLine();if(pos+65536<sz&&SmallButton("Next 64 KiB"))preview(previewPath,"","",pos+65536);
                }
                string text=str(j,"text");copy(text);wrap(text);
            }
        }else{gap();wrap("Choose an output from Jobs or Germs, or browse for a local table. CSV and TSV files open with a plot and the full paged table.");}
        EndChild();
    }
    void sidebar(){
        PushStyleColor(ImGuiCol_ChildBg,paper);BeginChild("rail",{191,0},ImGuiChildFlags_AlwaysUseWindowPadding);
        if(logo){Image((ImTextureID)logo,{38,38});SameLine();}
        BeginGroup();PushFont(large);TextUnformatted("Nexus");PopFont();EndGroup();
        gap(3);cap("MIRUM   /   ANALYSIS");gap(4);
        for(int i=0;i<PageCount;i++){
            if(i==0||i==4||i==6||i==9){gap(4);cap(i==0?"ORGANISM":i==4?"RESEARCH":i==6?"INSTRUMENTS":"WORKSPACE");}
            PushID(i);PushStyleColor(ImGuiCol_Text,page==i?mint:ink);
            if(Selectable(titles[i],page==i,0,{0,27})){target.clear();go((Page)i);}
            PopStyleColor();PopID();
        }
        if(GetContentRegionAvail().y>98)SetCursorPosY(GetWindowHeight()-96);
        Separator();
        string dir=str(rpc.get("init"),"workspace");
        dim(brief(base(dir),18));tip(dir);
        auto& s=rpc.get("status");TextDisabled("%.1f GiB free",s.value("free",0.0)/1073741824.);
        EndChild();PopStyleColor();
    }
    void draw(){
        SetNextWindowPos({0,0});SetNextWindowSize(GetIO().DisplaySize);PushStyleVar(ImGuiStyleVar_WindowPadding,{0,0});
        Begin("Nexus",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoMove|ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoBringToFrontOnFocus);
        PopStyleVar();sidebar();SameLine(0,0);
        PushStyleColor(ImGuiCol_ChildBg,bg);BeginChild("area",{0,0},ImGuiChildFlags_AlwaysUseWindowPadding);PopStyleColor();
        PushFont(large);TextUnformatted(titles[page]);PopFont();
        auto& status=rpc.get("status");auto& active=at(status,"active");
        if(smokeLive.empty())live.release_if_inactive(str(at(active,"live"),"directory"));
        string text=!smokeLive.empty()&&page==Live?"Recorded session":active.empty()?"Idle":brief(str(active,"label"),22)+"  /  "+str(active,"state");
        text+="     "+str(status,"queued","0")+" queued";
        if(rpc.waiting.size()>(rpc.waiting.count("status")?1:0))text="Working    "+text;
        SameLine(std::max(345.f,GetWindowWidth()-CalcTextSize(text.c_str()).x-25));
        color(active.empty()?muted:mint,text);
        dim(descs[page]);Separator();
        if(!at(status,"tracking").empty()){color(amber,"Register update failed. Refresh the Germ index to retry.");tip(pretty(status["tracking"]));}
        if(!rpc.error.empty()){
            color(red,brief(rpc.error,88));tip(rpc.error);SameLine();if(SmallButton("Dismiss"))rpc.error.clear();
        }else if(GetTime()<rpc.showUntil)color(mint,brief(rpc.notice,88));
        PushID((int)page);
        switch(page){
            case Start:setup();break;case Live:monitor();break;case Runs:jobs();break;case Germs:germPage();break;
            case Experiments:experiment();break;case Register:reg();break;case Analysis:analyze();break;
            case Sources:sources();break;case Results:reports();break;case Files:files();break;default:break;
        }
        PopID();EndChild();
        if(closing)OpenPopup("Close Nexus?");
        if(BeginPopupModal("Close Nexus?",nullptr,ImGuiWindowFlags_AlwaysAutoResize)){
            TextUnformatted("Close the current job and cancel pending work?");
            TextUnformatted("Mirum saves at a tick boundary before exit.");
            if(Button("Keep running")){closing=false;CloseCurrentPopup();}
            SameLine();if(Button("Stop and close")){rpc.lost=true;CloseCurrentPopup();}
            EndPopup();
        }
        End();
    }
};
}
