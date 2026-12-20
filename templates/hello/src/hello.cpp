// The hello world of symbian-vs-devkit: a console-less EXE for Symbian Anna/Belle. It prints a few lines to the debug
// output (RDebug: the emulator's log, CODA's console) from functions a few calls deep, with locals to look at, so a
// debugger has something to stop in and step through. It ends with 0 when the sum is right.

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

void RunL()
{
    RDebug::Printf("svd_hello: start");
    User::LeaveIfError(Check(10));
    User::LeaveIfError(Check(100));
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
