package jvm;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.Arrays;

class Runner {
    public static void main(String[] args) throws Throwable {
        Class<?> module = Class.forName(args[0]);
        Method method = Arrays.stream(module.getDeclaredMethods())
            .filter(candidate -> candidate.getName().equals(args[1]))
            .findFirst()
            .orElseThrow(() -> new IllegalArgumentException("Неизвестная функция: " + args[1]));
        Class<?>[] types = method.getParameterTypes();
        if (args.length - 2 != types.length) {
            throw new IllegalArgumentException("Ожидалось аргументов: " + types.length);
        }

        Object[] values = new Object[types.length];
        for (int i = 0; i < types.length; i++) {
            values[i] = parse(types[i], args[i + 2]);
        }

        try {
            Object result = method.invoke(null, values);
            if (result instanceof int[]) {
                System.out.println(Arrays.toString((int[]) result));
            } else if (result instanceof Object[]) {
                System.out.println(Arrays.deepToString((Object[]) result));
            } else {
                System.out.println(result);
            }
        } catch (InvocationTargetException error) {
            throw error.getCause();
        }
    }

    private static Object parse(Class<?> type, String text) throws ReflectiveOperationException {
        if (type == int.class) {
            return Integer.valueOf(text);
        }
        if (!text.startsWith("[") || !text.endsWith("]")) {
            throw new IllegalArgumentException("Ожидался массив вида [1, 2, 3]: " + text);
        }
        String contents = text.substring(1, text.length() - 1).trim();
        int[] values = contents.isEmpty()
            ? new int[0]
            : Arrays.stream(contents.split(",", -1)).map(String::trim).mapToInt(Integer::parseInt).toArray();
        return type.getMethod("of", int[].class).invoke(null, (Object) values);
    }
}
