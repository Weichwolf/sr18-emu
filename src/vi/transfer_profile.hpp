// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

namespace sr18 {

class TransferProfile {
public:
  using Region = std::vector<std::uint32_t>;

  void enter(std::uint32_t address);
  [[nodiscard]] std::vector<Region> regions() const;

private:
  // The high and low words are the source and destination guest PCs.
  std::unordered_map<std::uint64_t, std::uint64_t> edges_;
  std::optional<std::uint32_t> previous_;
};

inline void TransferProfile::enter(std::uint32_t address) {
  constexpr unsigned address_bits = 32;
  if (previous_ && *previous_ != address) {
    const auto edge = (std::uint64_t{*previous_} << address_bits) | address;
    ++edges_[edge];
  }
  previous_ = address;
}

inline std::vector<TransferProfile::Region> TransferProfile::regions() const {
  constexpr std::size_t edge_limit = 192;
  constexpr std::size_t span_limit = 12;
  constexpr std::size_t region_limit = 12;
  constexpr unsigned address_bits = 32;

  struct Edge {
    std::uint64_t packed;
    std::uint64_t count;
  };

  struct Cluster {
    Region addresses;
    std::uint64_t weight{};
  };

  std::vector<Edge> ranked;
  ranked.reserve(edges_.size());
  for (const auto &[edge, count] : edges_) { ranked.push_back({.packed = edge, .count = count}); }
  const auto strongest =
      ranked.begin() + static_cast<std::ptrdiff_t>(std::min(ranked.size(), edge_limit));
  std::ranges::partial_sort(ranked, strongest, [](const Edge &left, const Edge &right) {
    if (left.count != right.count) { return left.count > right.count; }
    return left.packed < right.packed;
  });
  ranked.erase(strongest, ranked.end());

  std::unordered_map<std::uint32_t, std::size_t> membership;
  std::vector<Cluster> clusters;
  const auto cluster_for = [&](std::uint32_t address) {
    const auto [position, inserted] = membership.try_emplace(address, clusters.size());
    if (inserted) { clusters.push_back({.addresses = {address}}); }
    return position->second;
  };
  for (const auto &edge : ranked) {
    const auto from = static_cast<std::uint32_t>(edge.packed >> address_bits);
    const auto to = static_cast<std::uint32_t>(edge.packed);
    const auto left_index = cluster_for(from);
    const auto right_index = cluster_for(to);
    auto &left = clusters[left_index];
    auto &right = clusters[right_index];
    if (left_index == right_index) {
      left.weight += edge.count;
      continue;
    }
    if (left.addresses.size() + right.addresses.size() > span_limit) { continue; }
    for (const auto address : right.addresses) {
      left.addresses.push_back(address);
      membership.at(address) = left_index;
    }
    left.weight += right.weight + edge.count;
    right = {};
  }

  std::ranges::sort(clusters, std::greater{}, &Cluster::weight);
  std::vector<Region> result;
  for (auto &cluster : clusters) {
    if (cluster.weight == 0 || result.size() == region_limit) { break; }
    std::ranges::sort(cluster.addresses);
    result.push_back(std::move(cluster.addresses));
  }
  return result;
}

}
