package smoke;

public class Worker {
    private volatile boolean done;

    public void start() {
        Thread t = new Thread(new Runnable() {
            @Override
            public void run() {
                compute();
                done = true;
            }
        });
        t.start();
    }

    int compute() {
        int sum = 0;
        for (int i = 0; i < 1000; i++) {
            sum += i;
        }
        return sum;
    }

    public boolean isDone() {
        return done;
    }
}
