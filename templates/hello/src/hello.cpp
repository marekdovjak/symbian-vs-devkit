// The hello world of symbian-vs-devkit: a console-less EXE for Symbian Anna/Belle. It prints a few lines to the debug
// output (RDebug: the emulator's log, CODA's console) from functions a few calls deep, with locals to look at, so a
// debugger has something to stop in and step through. It ends with 0 when the sum is right. With a number of seconds
// on its command line (`svd_hello.exe 20`) it then waits that long, a line a second: a running program to interrupt.

#include <e32base.h>
#include <e32debug.h>

namespace
{
// 1^2 + 2^2 + ... + n^2; for n = 100 it is 338,350.
TInt64 SumOfSquares(TInt aCount)
{
    TInt64 sum = 0;

    for (TInt i = 1; i <= aCount; ++i)
    {
        const TInt64 square = TInt64(i) * i;

        sum += square;
    }

    return sum;
}

TInt64 Expected(TInt aCount)
{
    const TInt64 n = aCount;

    return n * (n + 1) * (2 * n + 1) / 6;
}

TInt Check(TInt aCount)
{
    const TInt64 sum = SumOfSquares(aCount);
    const TInt64 expected = Expected(aCount);

    RDebug::Printf("svd_hello: sum of squares 1..%d = %Ld (expected %Ld)", aCount, sum, expected);
    return sum == expected ? KErrNone : KErrGeneral;
}

// The seconds given on the command line, 0 without one.
TInt SecondsToWait()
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

void Wait(TInt aSeconds)
{
    for (TInt second = 1; second <= aSeconds; ++second)
    {
        User::After(1000000);
        RDebug::Printf("svd_hello: waited %d of %d s", second, aSeconds);
    }
}

void RunL()
{
    RDebug::Printf("svd_hello: start");
    User::LeaveIfError(Check(10));
    User::LeaveIfError(Check(100));
    Wait(SecondsToWait());
    RDebug::Printf("svd_hello: done");
}
} // namespace

GLDEF_C TInt E32Main()
{
    __UHEAP_MARK;

    CTrapCleanup* cleanup = CTrapCleanup::New();
    TInt error = KErrNoMemory;

    if (cleanup)
    {
        TRAP(error, RunL());
        delete cleanup;
    }

    RDebug::Printf("svd_hello: exit %d", error);
    __UHEAP_MARKEND;
    return error;
}
