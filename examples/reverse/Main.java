public final class Main {
    public static void main(String[] args) {
        ImmutableIntArray original = ImmutableIntArray.of(1, 2, 3, 4);
        ImmutableIntArray reversed = Reverse.main(original, original.length());

        System.out.println("Original: " + original);
        System.out.println("Reversed: " + reversed);
    }
}
