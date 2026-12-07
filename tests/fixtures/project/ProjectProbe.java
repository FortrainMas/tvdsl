import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.Arrays;

public class ProjectProbe {
    public static void main(String[] args) {
        int flags = GrowthModule.class.getModifiers();
        check(Modifier.isPublic(flags) && Modifier.isFinal(flags), "module must be public final");
        for (Method method : GrowthModule.class.getDeclaredMethods()) {
            flags = method.getModifiers();
            check(Modifier.isPublic(flags) && Modifier.isStatic(flags), "method ABI: " + method.getName());
        }

        ImmutableIntArray first = GrowthModule.first();
        checkArray(first, 42);
        ImmutableIntArray grown = GrowthModule.copyAndGrow(first, 3, 17);
        checkArray(grown, 42, 0, 0, 17);
        checkArray(GrowthModule.grow(), 42, 0, 0, 17);
        checkArray(GrowthModule.locals(), 42, 0, 0, 17);
        check(GrowthModule.emptyLength() == 0, "a local array starts empty");

        ImmutableIntArray changed = GrowthModule.copyAndGrow(grown, 0, 9);
        checkArray(changed, 9, 0, 0, 17);
        checkArray(grown, 42, 0, 0, 17);
        checkArray(first, 42);
        check(first != grown && grown != changed, "updates must return new objects");

        check(Arrays.equals(GrowthModule.shape(grown), new int[] {17, 4}), "returns order");
        check(GrowthModule.summary(grown) == 174, "Funny tuple call");

        Object[] mixed = GrowthModule.appendAndSize(first, 17);
        check(mixed.length == 2 && Integer.valueOf(2).equals(mixed[0]), "mixed tuple size");
        checkArray((ImmutableIntArray) mixed[1], 42, 17);
        check(GrowthModule.unpackMixed(first, 17) == 19, "Funny mixed tuple call");
        System.out.println("JVM ABI and array growth OK");
    }

    private static void checkArray(ImmutableIntArray array, int... expected) {
        check(array.length() == expected.length, "array length");
        for (int i = 0; i < expected.length; i++) {
            check(array.get(i) == expected[i], "array value at " + i);
        }
    }

    private static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }
}
