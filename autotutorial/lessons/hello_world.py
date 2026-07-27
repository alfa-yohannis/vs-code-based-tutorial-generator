"""Java Hello World: type -> explain(highlight) -> run -> edit & re-run.

A hand-written example lesson. The same shape is what `generate` emits as YAML.
"""
from autotutorial.config import Step

RUNCMD = "javac HelloWorld.java && java HelloWorld"

STEPS = [
    # PHASE A — write it
    Step("say", say="Let's write a simple Hello World program in Java, step by step."),
    Step("type", say="First, we declare a public class named HelloWorld. The name must match the file name.",
         code="public class HelloWorld {"),
    Step("type", say="Inside it, the main method, the entry point the Java runtime calls first.",
         code="    public static void main(String[] args) {"),
    Step("type", say="Then we print a message using System dot out dot print line.",
         code='        System.out.println("Hello, World!");'),
    Step("type", say="Finally, we close the method and the class with curly braces.",
         code="    }\n}"),

    # PHASE B — explain each part while highlighting it
    Step("find", say="Now, each part. This declares a class called HelloWorld. The keyword class defines it, and public means it can be used from anywhere.",
         target="public class HelloWorld"),
    Step("find", say="static means the method belongs to the class itself, so Java can call it without creating an object.",
         target="static"),
    Step("find", say="void means the main method returns no value.", target="void"),
    Step("find", say="main is the special name the Java Virtual Machine looks for. Execution always begins here.",
         target="main"),
    Step("find", say="String array args lets the program receive command line arguments as text when it starts.",
         target="String[] args"),
    Step("find", say="System dot out is the console, and println prints a line of text to it.",
         target="System.out.println"),
    Step("find", say="And this is the message we print, a string literal in double quotes.",
         target='"Hello, World!"'),

    # PHASE C — run it
    Step("say", say="So what does it do? When you run it, it prints Hello, World to the console. Let's try."),
    Step("run", say="We compile it with javac, then run it with java.", cmd=RUNCMD),

    # PHASE D — change the message and re-run, twice
    Step("say", say="The best part: we can change the code and run it again."),
    Step("replace", say="Let's replace the message with, Hello, Java.",
         find='"Hello, World!"', replacement='"Hello, Java!"'),
    Step("run", say="Recompile, run again, and the output changes.", cmd=RUNCMD),
    Step("replace", say="Let's change it once more.",
         find='"Hello, Java!"', replacement='"Java is fun to learn!"'),
    Step("run", say="Run it again, and there's our new message.", cmd=RUNCMD),
    Step("say", say="And that's it. You can keep editing and re-running to see your changes instantly."),
]
