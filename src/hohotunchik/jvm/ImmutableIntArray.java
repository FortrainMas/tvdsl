import java.util.Arrays;

public final class ImmutableIntArray {
    private final int[] data;

    private ImmutableIntArray(int[] data) {
        this.data = data;
    }

    public static ImmutableIntArray of(int... values) {
        return copyOf(values);
    }

    public static ImmutableIntArray copyOf(int[] values) {
        return new ImmutableIntArray(values.clone());
    }

    public int length() {
        return data.length;
    }

    public int get(int index) {
        return data[index];
    }

    public ImmutableIntArray with(int index, int value) {
        if (index < 0) {
            throw new ArrayIndexOutOfBoundsException(index);
        }
        if (index == Integer.MAX_VALUE) {
            throw new OutOfMemoryError("Required array length exceeds the JVM limit");
        }
        int[] updated = Arrays.copyOf(data, Math.max(data.length, index + 1));
        updated[index] = value;
        return new ImmutableIntArray(updated);
    }

    @Override
    public String toString() {
        return Arrays.toString(data);
    }
}
