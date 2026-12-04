#pragma once
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace mg {

inline long long nowMs()
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

inline void sleepMs(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }

// One complete line per call, so a parent process can parse the output.
inline void say(const std::string& line)
{
    static std::mutex mutex;
    std::lock_guard<std::mutex> lock(mutex);
    std::fputs((line + "\n").c_str(), stdout);
    std::fflush(stdout);
}

inline std::vector<std::string> words(const std::string& line)
{
    std::istringstream input(line);
    std::vector<std::string> result;
    for (std::string word; input >> word;) result.push_back(word);
    return result;
}

inline bool splitAddress(const std::string& text, std::string& host, int& port)
{
    const auto colon = text.rfind(':');
    if (colon == std::string::npos) return false;
    host = text.substr(0, colon);
    port = std::atoi(text.c_str() + colon + 1);
    return port > 0 && port < 65536;
}

}
