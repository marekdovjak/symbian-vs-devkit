# The OpenGL ES 2.0 template: a full-screen window, EGL, a turning triangle; an entry in the phone's menu.
symbian_add_exe(NAME svd_gles UID3 0xE7DE0002 CAPTION "SVD GLES" APPLICATION
                SOURCES src/gles.cpp
                LIBRARIES ws32 apgrfx libEGL libGLESv2)
