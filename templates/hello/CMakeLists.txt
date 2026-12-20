# The hello world: an EXE without UI, UID of the test range, no capabilities.
symbian_add_exe(
    NAME svd_hello
    UID3 0xE7DE0001
    CAPTION "SVD hello"
    SOURCES src/hello.cpp)
