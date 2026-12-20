// The OpenGL ES 2.0 template of symbian-vs-devkit: a full-screen window straight from the window server (no Avkon, no
// application framework), EGL on it, an OpenGL ES 2.0 context and a turning coloured triangle. It follows the screen
// when it turns (the E7's keyboard, the 808 on its side), prints its frame rate to the debug output every 5 seconds,
// and ends on Escape, the right soft key, the red key or a tap in the top-right corner; with a number of seconds on
// its command line (`svd_gles.exe 10`) it ends by itself after them.
//
// After the window server's and EGL's model in su27-flanker-reborn's window test (MIT, the same author).

#include <apgwgnam.h>
#include <e32base.h>
#include <e32debug.h>
#include <e32keys.h>
#include <w32std.h>

#include <EGL/egl.h>
#include <GLES2/gl2.h>

namespace
{
const TInt KUid3 = 0xE7DE0002;
const TInt KCornerPixels = 64;        // the top-right corner that ends the program when tapped
const TInt KReportMicroseconds = 5000000;

const char KVertexShader[] =
    "attribute vec2 aPosition;\n"
    "attribute vec3 aColour;\n"
    "uniform float uAngle;\n"
    "uniform vec2 uScale;\n"
    "varying vec3 vColour;\n"
    "void main()\n"
    "{\n"
    "    float c = cos(uAngle);\n"
    "    float s = sin(uAngle);\n"
    "    vec2 turned = vec2(c * aPosition.x - s * aPosition.y, s * aPosition.x + c * aPosition.y);\n"
    "    gl_Position = vec4(turned * uScale, 0.0, 1.0);\n"
    "    vColour = aColour;\n"
    "}\n";

const char KFragmentShader[] =
    "precision mediump float;\n"
    "varying vec3 vColour;\n"
    "void main()\n"
    "{\n"
    "    gl_FragColor = vec4(vColour, 1.0);\n"
    "}\n";

// x, y, r, g, b of the triangle's corners.
const GLfloat KTriangle[] = {
    0.0f,   0.8f,  1.0f, 0.2f, 0.2f,
    -0.7f, -0.4f,  0.2f, 1.0f, 0.2f,
    0.7f,  -0.4f,  0.2f, 0.4f, 1.0f,
};

// The seconds given on the command line, 0 without them (then the program runs until it is ended).
TInt SecondsToRun()
{
    TBuf<16> line;
    if (User::CommandLineLength() > line.MaxLength())
    {
        return 0;
    }
    User::CommandLine(line);
    TLex lex(line);
    TInt seconds = 0;
    return lex.Val(seconds) == KErrNone && seconds > 0 ? seconds : 0;
}

// The program's name in the task list (the menu's list of running programs).
void NameForTaskListL(RWsSession& aWs, RWindowGroup& aGroup)
{
    CApaWindowGroupName* name = CApaWindowGroupName::NewLC(aWs);
    name->SetAppUid(TUid::Uid(KUid3));
    name->SetCaptionL(_L("SVD GLES"));
    name->SetHidden(EFalse);
    name->SetSystem(EFalse);
    name->SetWindowGroupName(aGroup);
    CleanupStack::PopAndDestroy(name);
}

GLuint CompileShader(GLenum aKind, const char* aSource)
{
    const GLuint shader = glCreateShader(aKind);
    glShaderSource(shader, 1, &aSource, NULL);
    glCompileShader(shader);
    GLint compiled = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &compiled);
    if (!compiled)
    {
        char log[256] = "";
        glGetShaderInfoLog(shader, sizeof(log), NULL, log);
        RDebug::Printf("svd_gles: the %s shader does not compile: %s",
                       aKind == GL_VERTEX_SHADER ? "vertex" : "fragment", log);
        glDeleteShader(shader);
        return 0;
    }
    return shader;
}

GLuint LinkProgram()
{
    const GLuint vertex = CompileShader(GL_VERTEX_SHADER, KVertexShader);
    const GLuint fragment = CompileShader(GL_FRAGMENT_SHADER, KFragmentShader);
    if (vertex == 0 || fragment == 0)
    {
        return 0;
    }
    const GLuint program = glCreateProgram();
    glAttachShader(program, vertex);
    glAttachShader(program, fragment);
    glBindAttribLocation(program, 0, "aPosition");
    glBindAttribLocation(program, 1, "aColour");
    glLinkProgram(program);
    glDeleteShader(vertex);
    glDeleteShader(fragment);
    GLint linked = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &linked);
    if (!linked)
    {
        RDebug::Printf("svd_gles: the program does not link");
        glDeleteProgram(program);
        return 0;
    }
    return program;
}

// The window and the drawing; returns how it ended.
class CScene
{
public:
    CScene(RWsSession& aWs, CWsScreenDevice& aScreen, RWindow& aWindow)
        : iWs(aWs), iScreen(aScreen), iWindow(aWindow)
    {
    }

    ~CScene()
    {
        if (iDisplay != EGL_NO_DISPLAY)
        {
            eglMakeCurrent(iDisplay, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
            if (iProgram != 0)
            {
                glDeleteProgram(iProgram);
            }
            if (iContext != EGL_NO_CONTEXT)
            {
                eglDestroyContext(iDisplay, iContext);
            }
            if (iSurface != EGL_NO_SURFACE)
            {
                eglDestroySurface(iDisplay, iSurface);
            }
            eglTerminate(iDisplay);
        }
    }

    TInt Start()
    {
        iDisplay = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        EGLint major = 0;
        EGLint minor = 0;
        if (iDisplay == EGL_NO_DISPLAY || !eglInitialize(iDisplay, &major, &minor))
        {
            RDebug::Printf("svd_gles: eglInitialize failed: 0x%x", eglGetError());
            iDisplay = EGL_NO_DISPLAY;
            return KErrNotSupported;
        }
        const EGLint wanted[] = {EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
                                 EGL_RED_SIZE, 5, EGL_GREEN_SIZE, 6, EGL_BLUE_SIZE, 5, EGL_NONE};
        EGLint count = 0;
        if (!eglChooseConfig(iDisplay, wanted, &iConfig, 1, &count) || count == 0)
        {
            RDebug::Printf("svd_gles: no EGL configuration for OpenGL ES 2.0: 0x%x", eglGetError());
            return KErrNotSupported;
        }
        eglBindAPI(EGL_OPENGL_ES_API);
        const EGLint contextAttributes[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
        iContext = eglCreateContext(iDisplay, iConfig, EGL_NO_CONTEXT, contextAttributes);
        if (iContext == EGL_NO_CONTEXT || !MakeSurface())
        {
            RDebug::Printf("svd_gles: no OpenGL ES 2.0 context: 0x%x", eglGetError());
            return KErrNotSupported;
        }
        RDebug::Printf("svd_gles: EGL %d.%d, %s", major, minor, reinterpret_cast<const char*>(glGetString(GL_RENDERER)));
        iProgram = LinkProgram();
        if (iProgram == 0)
        {
            return KErrGeneral;
        }
        iAngleLocation = glGetUniformLocation(iProgram, "uAngle");
        iScaleLocation = glGetUniformLocation(iProgram, "uScale");
        return KErrNone;
    }

    // The screen turned: the window takes the new mode's size and EGL a new surface for it.
    TBool FollowScreen()
    {
        const TInt mode = iScreen.CurrentScreenMode();
        iScreen.SetAppScreenMode(mode);
        TPixelsAndRotation sizeAndRotation;
        iScreen.GetScreenModeSizeAndRotation(mode, sizeAndRotation);
        iWindow.SetExtent(TPoint(0, 0), sizeAndRotation.iPixelSize);
        iWs.Flush();
        eglMakeCurrent(iDisplay, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        eglDestroySurface(iDisplay, iSurface);
        iSurface = EGL_NO_SURFACE;
        return MakeSurface();
    }

    void Draw(GLfloat aAngle)
    {
        glClearColor(0.05f, 0.05f, 0.15f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        glUseProgram(iProgram);
        glUniform1f(iAngleLocation, aAngle);
        // The triangle keeps its shape on a screen of any side lengths.
        const GLfloat shorter = static_cast<GLfloat>(iWidth < iHeight ? iWidth : iHeight);
        glUniform2f(iScaleLocation, shorter / iWidth, shorter / iHeight);
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 5 * sizeof(GLfloat), KTriangle);
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 5 * sizeof(GLfloat), KTriangle + 2);
        glEnableVertexAttribArray(0);
        glEnableVertexAttribArray(1);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        eglSwapBuffers(iDisplay, iSurface);
    }

    TInt Width() const { return iWidth; }

private:
    TBool MakeSurface()
    {
        iSurface = eglCreateWindowSurface(iDisplay, iConfig, &iWindow, NULL);
        if (iSurface == EGL_NO_SURFACE || !eglMakeCurrent(iDisplay, iSurface, iSurface, iContext))
        {
            return EFalse;
        }
        eglQuerySurface(iDisplay, iSurface, EGL_WIDTH, &iWidth);
        eglQuerySurface(iDisplay, iSurface, EGL_HEIGHT, &iHeight);
        glViewport(0, 0, iWidth, iHeight);
        RDebug::Printf("svd_gles: surface %dx%d", iWidth, iHeight);
        return ETrue;
    }

    RWsSession& iWs;
    CWsScreenDevice& iScreen;
    RWindow& iWindow;
    EGLDisplay iDisplay = EGL_NO_DISPLAY;
    EGLConfig iConfig = NULL;
    EGLContext iContext = EGL_NO_CONTEXT;
    EGLSurface iSurface = EGL_NO_SURFACE;
    EGLint iWidth = 1;
    EGLint iHeight = 1;
    GLuint iProgram = 0;
    GLint iAngleLocation = -1;
    GLint iScaleLocation = -1;
};

// True for the events that end the program.
TBool EndsProgram(const TWsEvent& aEvent, TInt aWidth)
{
    if (aEvent.Type() == EEventKey)
    {
        const TUint code = aEvent.Key()->iCode;
        return code == EKeyEscape || code == EKeyDevice1 || code == EKeyNo;
    }
    if (aEvent.Type() == EEventPointer)
    {
        const TPointerEvent& pointer = *aEvent.Pointer();
        return pointer.iType == TPointerEvent::EButton1Down && pointer.iPosition.iX >= aWidth - KCornerPixels &&
               pointer.iPosition.iY < KCornerPixels;
    }
    return EFalse;
}

TInt DrawUntilEnd(RWsSession& aWs, CWsScreenDevice& aScreen, RWindow& aWindow, TInt aSeconds)
{
    CScene scene(aWs, aScreen, aWindow);
    TInt error = scene.Start();
    if (error != KErrNone)
    {
        return error;
    }

    TRequestStatus eventStatus;
    aWs.EventReady(&eventStatus);
    TTime start;
    start.UniversalTime();
    TTime lastReport = start;
    TInt frames = 0;
    TInt framesSinceReport = 0;
    GLfloat angle = 0.0f;
    TBool running = ETrue;

    while (running)
    {
        // The window server's events, without waiting: the drawing goes on between them.
        while (running && eventStatus != KRequestPending)
        {
            User::WaitForRequest(eventStatus);    // completed already: takes its signal
            TWsEvent event;
            aWs.GetEvent(event);
            if (EndsProgram(event, scene.Width()))
            {
                running = EFalse;
                break;
            }
            if (event.Type() == EEventScreenDeviceChanged && !scene.FollowScreen())
            {
                RDebug::Printf("svd_gles: no surface after the screen turned: 0x%x", eglGetError());
                error = KErrGeneral;
                running = EFalse;
                break;
            }
            aWs.EventReady(&eventStatus);
        }
        if (!running)
        {
            break;
        }

        scene.Draw(angle);
        angle += 0.03f;
        ++frames;
        ++framesSinceReport;

        TTime now;
        now.UniversalTime();
        const TInt64 sinceReport = now.MicroSecondsFrom(lastReport).Int64();
        if (sinceReport >= KReportMicroseconds)
        {
            RDebug::Printf("svd_gles: %d frames a second", static_cast<TInt>(framesSinceReport * 1000000LL / sinceReport));
            User::ResetInactivityTime();    // the backlight stays on while it runs
            lastReport = now;
            framesSinceReport = 0;
        }
        if (aSeconds > 0 && now.MicroSecondsFrom(start).Int64() >= aSeconds * 1000000LL)
        {
            running = EFalse;
        }
    }

    if (eventStatus == KRequestPending)
    {
        aWs.EventReadyCancel();
    }
    User::WaitForRequest(eventStatus);
    RDebug::Printf("svd_gles: %d frames", frames);
    return error;
}

TInt RunL()
{
    RDebug::Printf("svd_gles: start");
    RWsSession ws;
    User::LeaveIfError(ws.Connect());
    CleanupClosePushL(ws);
    CWsScreenDevice* screen = new (ELeave) CWsScreenDevice(ws);
    CleanupStack::PushL(screen);
    User::LeaveIfError(screen->Construct());

    RWindowGroup group(ws);
    User::LeaveIfError(group.Construct(reinterpret_cast<TUint32>(&group), ETrue));
    CleanupClosePushL(group);
    NameForTaskListL(ws, group);
    group.SetOrdinalPosition(0);
    group.EnableScreenChangeEvents();
    screen->SetAppScreenMode(screen->CurrentScreenMode());

    RWindow window(ws);
    User::LeaveIfError(window.Construct(group, reinterpret_cast<TUint32>(&window)));
    CleanupClosePushL(window);
    window.SetExtent(TPoint(0, 0), screen->SizeInPixels());
    window.Activate();
    ws.Flush();

    const TInt result = DrawUntilEnd(ws, *screen, window, SecondsToRun());
    CleanupStack::PopAndDestroy(4, &ws);    // window, group, screen, ws
    return result;
}
} // namespace

// The window server's and EGL's own code uses the cleanup stack: the thread needs one and a trap around the run.
GLDEF_C TInt E32Main()
{
    __UHEAP_MARK;
    CTrapCleanup* cleanup = CTrapCleanup::New();
    TInt result = KErrNoMemory;
    if (cleanup)
    {
        TRAPD(leave, result = RunL());
        if (leave != KErrNone)
        {
            result = leave;
        }
        delete cleanup;
    }
    RDebug::Printf("svd_gles: exit %d", result);
    __UHEAP_MARKEND;
    return result;
}
