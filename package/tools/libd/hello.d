// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/// Made by the D compiler on BFOS, with nothing in it about BFOS
import core.stdc.stdio : printf;

class Animal
{
    abstract string noise();
}

class Cat : Animal
{
    override string noise() { return "meow"; }
}

int main(string[] args)
{
    int[string] counts;
    foreach (word; ["one", "two", "one"])
        counts[word]++;
    Animal cat = new Cat;
    try
        throw new Exception(cat.noise() ~ " caught");
    catch (Exception e)
        printf("D says %.*s, %d and %d\n", cast(int) e.msg.length, e.msg.ptr, counts["one"], cast(int) args.length);
    return 0;
}
