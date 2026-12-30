// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// The C++ library's threads, and what waits for them. Then its file systems
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <future>
#include <iostream>
#include <mutex>
#include <shared_mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using namespace std::chrono_literals;
namespace fs = std::filesystem;

static int failed = 0;

static void check(bool ok, const char *what)
{
	if (!ok) {
		std::cout << "WRONG: " << what << '\n';
		failed++;
	}
}

static std::atomic<int> ended;

struct Mine {
	int count = 0;
	~Mine() { ended++; }
};
static thread_local Mine mine;

// Some threads count together, each with something of its own too
static void counting()
{
	std::mutex lock;
	std::atomic<int> quick = 0;
	int count = 0, caught = 0;
	std::vector<std::thread> threads;
	for (int i = 0; i < 8; i++)
		threads.emplace_back([&, i] {
			for (int j = 0; j < 2000; j++) {
				std::unique_lock<std::mutex> l(lock);
				count++;
				quick++;
				mine.count++;
			}
			try {
				throw std::runtime_error(std::to_string(i));
			} catch (const std::exception &e) {
				std::lock_guard<std::mutex> l(lock);
				caught += (e.what() == std::to_string(i));
				check(mine.count == 2000, "thread_local");
			}
		});
	for (auto &t : threads)
		t.join();
	check(count == 16000 && quick == 16000, "a mutex, or an atomic");
	check(caught == 8, "exceptions");
	check(ended == 8 && mine.count == 0, "each thread's own");
}

// One gives the others numbers
static void waiting()
{
	std::mutex lock;
	std::condition_variable some;
	std::deque<int> numbers;
	bool over = false;
	std::atomic<long> sum = 0;
	std::vector<std::thread> threads;
	for (int i = 0; i < 4; i++)
		threads.emplace_back([&] {
			std::unique_lock<std::mutex> l(lock);
			while (true) {
				some.wait(l, [&] { return over || !numbers.empty(); });
				if (numbers.empty())
					return;
				sum += numbers.front();
				numbers.pop_front();
			}
		});
	for (int i = 1; i <= 1000; i++) {
		{
			std::lock_guard<std::mutex> l(lock);
			numbers.push_back(i);
		}
		some.notify_one();
	}
	{
		std::lock_guard<std::mutex> l(lock);
		over = true;
	}
	some.notify_all();
	for (auto &t : threads)
		t.join();
	check(sum == 500500, "a condition variable");
	std::unique_lock<std::mutex> l(lock);
	const auto start = std::chrono::steady_clock::now();
	check(some.wait_for(l, 200ms) == std::cv_status::timeout, "wait_for");
	std::this_thread::sleep_for(100ms);
	const auto took = std::chrono::steady_clock::now() - start;
	check(took >= 280ms && took < 3s, "how long it waited");
}

static void others()
{
	auto f = std::async(std::launch::async, [] { return 6 * 7; });
	check(f.get() == 42, "async");
	auto bad = std::async(std::launch::async, []() -> int { throw std::out_of_range("async"); });
	try {
		bad.get();
		check(false, "an exception from async");
	} catch (const std::out_of_range &) {
	}
	std::shared_timed_mutex shared;
	std::timed_mutex timed;
	shared.lock_shared();
	timed.lock();
	std::thread([&] {
		check(shared.try_lock_shared_for(1s), "two that read");
		check(!shared.try_lock_for(50ms), "one that writes, while another reads");
		shared.unlock_shared();
		check(!timed.try_lock_for(50ms), "a mutex that's locked");
	}).join();
	shared.unlock_shared();
	check(shared.try_lock(), "one that writes");
	std::once_flag once;
	int times = 0;
	for (int i = 0; i < 3; i++)
		std::call_once(once, [&] { times++; });
	check(times == 1, "call_once");
}

static void files()
{
	const fs::path top = "/mem/fs-test";
	fs::remove_all(top);
	check(fs::create_directories(top / "a/b"), "create_directories");
	std::ofstream(top / "a/b/file.txt") << "twelve bytes";
	check(fs::file_size(top / "a/b/file.txt") == 12, "file_size");
	fs::create_symlink("b/file.txt", top / "a/link");
	check(fs::is_symlink(top / "a/link") && fs::read_symlink(top / "a/link") == "b/file.txt", "a link");
	check(fs::canonical(top / "a/link") == top / "a/b/file.txt", "canonical");
	int count = 0;
	for (const auto &e : fs::recursive_directory_iterator(top))
		count += !e.path().empty();
	check(count == 4, "recursive_directory_iterator");
	fs::copy(top / "a", top / "copy", fs::copy_options::recursive | fs::copy_options::copy_symlinks);
	check(fs::file_size(top / "copy/link") == 12, "copy");
	fs::rename(top / "copy", top / "moved");
	check(fs::exists(top / "moved/b") && !fs::exists(top / "copy"), "rename");
	check(fs::relative(top / "a/b", top / "moved") == "../a/b", "relative");
	fs::current_path(top);
	check(fs::current_path() == top && fs::absolute("a") == top / "a", "current_path");
	fs::current_path("/");
	// (a, b, its file, a link, and then moved with the same, and the top)
	check(fs::remove_all(top) == 9 && !fs::exists(top), "remove_all");
}

int main()
{
	counting();
	waiting();
	others();
	files();
	std::cout << (failed ? "threads: something's wrong" : "threads: all right") << std::endl;
	return failed;
}
