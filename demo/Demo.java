public class Demo {
    public static void main(String[] args) {
        ImmutableIntArray scores = ImmutableIntArray.of(8, 12, 10);
        printScores("Original scores", scores);

        ImmutableIntArray improved = ScoreModule.improveFirst(scores, 7);
        printScores("Improved scores", improved);
        System.out.println("Original after update: " + scores);
    }

    private static void printScores(String label, ImmutableIntArray scores) {
        int[] stats = ScoreModule.stats(scores);
        System.out.printf("%s: %s (total=%d, best=%d)%n", label, scores, stats[0], stats[1]);
    }
}
