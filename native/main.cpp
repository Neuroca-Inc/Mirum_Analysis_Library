// Linux desktop entrypoint. Headless checks use the same GL renderer via EGL.
#include "app.hpp"
#include "imgui_impl_glfw.h"
#include "imgui_impl_opengl3.h"
#include <GLFW/glfw3.h>
#include <chrono>
#include <csignal>
#include <dlfcn.h>
#include <thread>
#include <stdexcept>
#include <vector>

extern "C" {
void glViewport(int,int,int,int);
void glClearColor(float,float,float,float);
void glClear(unsigned);
void glReadPixels(int,int,int,int,unsigned,unsigned,void*);
void glGenTextures(int,unsigned*);
void glDeleteTextures(int,const unsigned*);
void glBindTexture(unsigned,unsigned);
void glTexImage2D(unsigned,int,int,int,int,int,unsigned,unsigned,const void*);
void glTexParameteri(unsigned,unsigned,int);
void* eglGetPlatformDisplay(unsigned,void*,const intptr_t*);
unsigned eglInitialize(void*,int*,int*);
unsigned eglBindAPI(unsigned);
unsigned eglChooseConfig(void*,const int*,void**,int,int*);
void* eglCreatePbufferSurface(void*,void*,const int*);
void* eglCreateContext(void*,void*,void*,const int*);
unsigned eglMakeCurrent(void*,void*,void*,void*);
unsigned eglTerminate(void*);
}
namespace desk {
constexpr int W=1400,H=900;
struct Offscreen {
    void* display=nullptr;
    void init(){
        display=eglGetPlatformDisplay(0x31DD,nullptr,nullptr); // EGL_PLATFORM_SURFACELESS_MESA
        if(!display||!eglInitialize(display,nullptr,nullptr)||!eglBindAPI(0x30a2))
            throw std::runtime_error("EGL could not start Mesa OpenGL");
        int config[]={0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3038};
        int size[]={0x3057,W,0x3056,H,0x3038};
        void* fmt=nullptr;int n=0;
        if(!eglChooseConfig(display,config,&fmt,1,&n)||n<1)throw std::runtime_error("No EGL pbuffer");
        auto surface=eglCreatePbufferSurface(display,fmt,size);
        auto context=eglCreateContext(display,fmt,nullptr,nullptr);
        if(!eglMakeCurrent(display,surface,surface,context))throw std::runtime_error("No EGL rendering context");
    }
    void save(const fs::path& file){
        std::vector<unsigned char> rgb(W*H*3);
        glReadPixels(0,0,W,H,0x1907,0x1401,rgb.data());
        std::ofstream out(file,std::ios::binary);out<<"P6\n"<<W<<" "<<H<<"\n255\n";
        for(int y=H-1;y>=0;y--)out.write((char*)rgb.data()+y*W*3,W*3);
        if(!out)throw std::runtime_error("Offscreen capture failed");
    }
    ~Offscreen(){if(display)eglTerminate(display);}
};
void loadLogo(GLFWwindow* win){
    void* lib=nullptr;
    for(auto v:{"libwebp.so.7","libwebp.so.6","libwebp.so"})if((lib=dlopen(v,RTLD_LAZY)))break;
    if(!lib)return;
    auto decode=(unsigned char*(*)(const unsigned char*,size_t,int*,int*))dlsym(lib,"WebPDecodeRGBA");
    auto freePixels=(void(*)(void*))dlsym(lib,"WebPFree");
    std::ifstream f("neuroca.webp",std::ios::binary);
    std::vector<unsigned char> buf((std::istreambuf_iterator<char>(f)),{});
    GLFWimage image{};
    if(decode&&freePixels&&!buf.empty()&&(image.pixels=decode(buf.data(),buf.size(),&image.width,&image.height))){
        if(win)glfwSetWindowIcon(win,1,&image);
        glGenTextures(1,&logo);glBindTexture(0x0DE1,logo);
        glTexParameteri(0x0DE1,0x2801,0x2601);glTexParameteri(0x0DE1,0x2800,0x2601);
        glTexImage2D(0x0DE1,0,0x1908,image.width,image.height,0,0x1908,0x1401,image.pixels);
        freePixels(image.pixels);
    }
    dlclose(lib);
}
void fonts(){
    auto& io=GetIO();io.IniFilename=nullptr;io.LogFilename=nullptr;
    auto font=[&](float px,bool heavy){
        ImFontConfig config;config.OversampleH=2;config.OversampleV=1;
        string suffix=heavy?"-Bold":"-Regular";
        static const ImWchar ranges[]={32,0x24F,0x370,0x3ff,0x400,0x4ff,0x2000,0x206f,0x2190,0x21ff,0x2200,0x22ff,0};
        for(string p:{"/usr/share/fonts/truetype/open-sans/OpenSans"+suffix+".ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans"+string(heavy?"-Bold":"")+".ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSans"+suffix+".ttf"})
            if(fs::exists(p))return io.Fonts->AddFontFromFileTTF(p.c_str(),px,&config,ranges);
        config.SizePixels=px;return io.Fonts->AddFontDefault(&config);
    };
    body=font(17,false);bold=font(17,true);large=font(26,true);small=font(14,true);
}
int run(int argc,char** argv){
    const bool test=argc>2;
    const int fps=argc>1?std::clamp(std::atoi(argv[1]),5,60):30;
    Offscreen off;GLFWwindow* window=nullptr;
    if(test)off.init();
    else {
        glfwSetErrorCallback([](int,const char* e){std::cerr<<e<<"\n";});
        if(!glfwInit())throw std::runtime_error("Open Nexus from a Linux desktop session with GLFW 3 and OpenGL.");
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR,3);glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR,3);
        glfwWindowHint(GLFW_OPENGL_PROFILE,GLFW_OPENGL_CORE_PROFILE);
        auto m=glfwGetPrimaryMonitor();auto mode=m?glfwGetVideoMode(m):nullptr;
        window=glfwCreateWindow(mode?std::min(W,mode->width-30):W,mode?std::min(H,mode->height-85):H,
            "Nexus  /  Mirum Analysis Library",nullptr,nullptr);
        if(!window)throw std::runtime_error("Could not open OpenGL 3.3. Try --software.");
        glfwSetWindowSizeLimits(window,1024,640,GLFW_DONT_CARE,GLFW_DONT_CARE);
        glfwMakeContextCurrent(window);glfwSwapInterval(1);
    }
    IMGUI_CHECKVERSION();CreateContext();ImPlot::CreateContext();fonts();style();loadLogo(window);
    auto& io=GetIO();io.ConfigFlags|=ImGuiConfigFlags_NavEnableKeyboard;
    if(window)ImGui_ImplGlfw_InitForOpenGL(window,true);
    if(!ImGui_ImplOpenGL3_Init("#version 330"))throw std::runtime_error("OpenGL backend failed");
    App app;app.init();
    int frame=-1,sub=0;bool sampled=false;
    if(test&&std::getenv("NEXUS_TEST_RINGS"))app.smokeLive=std::getenv("NEXUS_TEST_RINGS");
    int total=PageCount+(app.smokeLive.empty()?0:9);
    auto start=std::chrono::steady_clock::now();
    while(!app.rpc.lost){
        auto before=std::chrono::steady_clock::now();
        if(window){
            glfwPollEvents();
            if(glfwWindowShouldClose(window)){
                auto& s=app.rpc.get("status");
                if(at(s,"active").empty()&&s.value("queued",0)==0&&!app.rpc.waiting.count("run")&&!app.rpc.waiting.count("experiment"))break;
                app.closing=true;glfwSetWindowShouldClose(window,0);
            }
        }
        app.pump();
        if(test&&frame<0){
            if(before-start>std::chrono::seconds(120))throw std::runtime_error("Controller timeout");
            if(!app.rpc.error.empty())throw std::runtime_error(app.rpc.error);
            if(!app.rpc.waiting.empty()){std::this_thread::sleep_for(std::chrono::milliseconds(10));continue;}
            if(!sampled){
                sampled=true;
                for(auto& row:at(app.rpc.get("search"),"items")){app.rpc.request("row",{{"id",row["id"]}});break;}
                for(auto& row:at(app.rpc.get("germs"),"items")){app.germId=str(row,"id");app.rpc.request("germ",{{"id",row["id"]}});break;}
                for(auto& row:at(app.rpc.get("status"),"jobs")){app.jobId=str(row,"id");app.rpc.request("detail",{{"id",row["id"]}});break;}
                if(auto p=std::getenv("NEXUS_TEST_TABLE"))app.preview(p);
                continue;
            }
            frame=0;
        }
        if(test){
            io.DisplaySize=ImVec2(W,H);io.DeltaTime=1.f/fps;
            app.page=frame<PageCount?(Page)frame:Live;
            if(frame>=PageCount&&sub==0)app.live.panel.select_tab=frame-PageCount;
        }
        ImGui_ImplOpenGL3_NewFrame();if(window)ImGui_ImplGlfw_NewFrame();NewFrame();
        app.draw();Render();
        int w=W,h=H;if(window)glfwGetFramebufferSize(window,&w,&h);
        glViewport(0,0,w,h);glClearColor(bg.x,bg.y,bg.z,1);glClear(0x4000);
        ImGui_ImplOpenGL3_RenderDrawData(GetDrawData());
        if(test){
            if(++sub==4){
                off.save(fs::path(argv[2])/(to_string(frame)+".ppm"));sub=0;
                if(++frame>=total)break;
            }
        }else{
            glfwSwapBuffers(window);
            int limit=glfwGetWindowAttrib(window,GLFW_ICONIFIED)?5:fps;
            std::this_thread::sleep_until(before+std::chrono::microseconds(1000000/limit));
        }
    }
    if(logo)glDeleteTextures(1,&logo);
    ImGui_ImplOpenGL3_Shutdown();if(window)ImGui_ImplGlfw_Shutdown();
    ImPlot::DestroyContext();DestroyContext();
    if(window){glfwDestroyWindow(window);glfwTerminate();}
    return test&&frame<total?1:0;
}
}
int main(int argc,char** argv){
    std::signal(SIGPIPE,SIG_IGN);
    try{return desk::run(argc,argv);}catch(const std::exception& e){std::cerr<<"Nexus: "<<e.what()<<"\n";return 1;}
}
