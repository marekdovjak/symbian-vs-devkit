// The hello world of symbian-vs-devkit: a console-less EXE for Symbian Anna/Belle. It prints a few lines to the debug
// output (RDebug: the emulator's log, CODA's console) from functions a few calls deep, with locals to look at, so a
// debugger has something to stop in and step through. It ends with 0 when the sum is right. Its command line asks for
// more, for trying a debugger: a number of seconds (`svd_hello.exe 20`) to wait that long, a line a second (a running
// program to interrupt); `panic` to end with the panic SVD-HELLO 42; `crash` to write through a null pointer (a CPU
// exception).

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

typedef TBuf<16> TCommandLine;

// The command line, empty when it is longer than any it may hold.
void ReadCommandLine(TCommandLine& aLine)
{
    aLine.Zero();
    if (User::CommandLineLength() <= aLine.MaxLength())
    {
        User::CommandLine(aLine);
    }
}

// The seconds given on the command line, 0 without them.
TInt SecondsToWait(const TCommandLine& aLine)
{
    TLex lex(aLine);
    TInt seconds = 0;
    return lex.Val(seconds) == KErrNone && seconds > 0 ? seconds : 0;
}

// What a debugger shows when a program fails: a panic, or a CPU exception (a write through a null pointer).
void Fail(const TCommandLine& aLine)
{
    if (aLine == _L("panic"))
    {
        RDebug::Printf("svd_hello: panic SVD-HELLO 42");
        User::Panic(_L("SVD-HELLO"), 42);
    }
    if (aLine == _L("crash"))
    {
        RDebug::Printf("svd_hello: a write through a null pointer");
        TInt* volatile nowhere = NULL;
        *nowhere = 42;
    }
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

    TCommandLine line;
    ReadCommandLine(line);
    Fail(line);
    Wait(SecondsToWait(line));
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
