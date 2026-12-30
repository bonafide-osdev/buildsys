// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// The C++ library: containers, streams, exceptions, and constructors before main
#include <algorithm>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

static std::vector<std::string> names{ "one", "two", "three" };

struct Guard {
	~Guard() { std::cout << "unwound\n"; }
};

static int find(const std::string &name)
{
	Guard g;
	const auto at = std::find(names.begin(), names.end(), name);
	if (at == names.end())
		throw std::out_of_range("no " + name);
	return static_cast<int>(at - names.begin());
}

int main(int, char **argv)
{
	std::cout << "C++ from " << argv[0] << '\n';
	std::map<std::string, int> where;
	for (const auto &n : names)
		where[n] = find(n);
	try {
		find("four");
		std::cout << "WRONG: nothing was thrown\n";
	} catch (const std::exception &e) {
		std::cout << "caught: " << e.what() << '\n';
	}
	std::ofstream("/mem/hello++") << 42 << ' ' << 1.5;
	int whole = 0;
	double part = 0;
	std::ifstream("/mem/hello++") >> whole >> part;
	std::ostringstream all;
	for (const auto &w : where)
		all << w.first << '=' << w.second << ' ';
	std::cout << all.str() << whole + part << std::endl;
	return whole == 42 ? 0 : 1;
}
