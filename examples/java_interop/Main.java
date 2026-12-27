public final class Main {
    public static void main(String[] args) {
        ImmutableIntArray original = ImmutableIntArray.of(3, 2);
        ImmutableIntArray updated = FunnyArrays.putAt(original, 4, 9);

        System.out.println("Original: " + original);
        System.out.println("Updated: " + updated);
        System.out.println("Updated length: " + updated.length());
    }
}
