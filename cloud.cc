#include <atomic>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <gz/msgs/pointcloud_packed.pb.h>
#include <gz/plugin/RegisterMore.hh>
#include <gz/sim/System.hh>
#include <gz/transport/Node.hh>

// Record the middle elevation row, in the upward sensor's own XYZ frame.
class Cloud : public gz::sim::System, public gz::sim::ISystemConfigure,
              public gz::sim::ISystemPreUpdate {
  std::ofstream stream;
  std::ofstream timing;
  std::atomic<std::int64_t> simNs{0};
  bool pilot = false;
  gz::transport::Node node;

  void record(const gz::msgs::PointCloudPacked &msg) {
    const auto received = std::chrono::steady_clock::now().time_since_epoch();
    const auto sim = std::chrono::nanoseconds(simNs.load());
    if (msg.width() != 480 || msg.height() != 3 || msg.is_bigendian() ||
        msg.field_size() < 3 || msg.field(0).offset() != 0 ||
        msg.field(1).offset() != 4 || msg.field(2).offset() != 8 ||
        msg.data().size() != 3 * msg.row_step()) {
      std::cerr << "Unexpected multibeam cloud layout\n";
      return;
    }
    const auto &stamp = msg.header().stamp();
    double time = stamp.sec() + stamp.nsec() * 1.e-9;
    std::int64_t seq = -1;
    for (const auto &entry : msg.header().data()) {
      if (entry.key() != "seq" || !entry.value_size()) continue;
      const auto &value = entry.value(0);
      const auto end = value.data() + value.size();
      const auto parsed = std::from_chars(value.data(), end, seq);
      if (parsed.ec != std::errc{} || parsed.ptr != end) seq = -1;
      break;
    }
    timing << time << ' ' << std::chrono::duration<double>(sim).count() << ' '
           << std::chrono::duration<double>(received).count() << ' ' << seq << '\n';
    stream.write(reinterpret_cast<const char *>(&time), sizeof(time));
    const char *row = msg.data().data() + msg.row_step();
    for (unsigned i = 0; i < msg.width(); ++i)
      stream.write(row + i * msg.point_step(), 3 * sizeof(float));
    if (pilot) stream.flush();
  }

 public:
  void Configure(const gz::sim::Entity &, const std::shared_ptr<const sdf::Element> &,
                 gz::sim::EntityComponentManager &, gz::sim::EventManager &) override {
    pilot = std::filesystem::exists("policy.txt");
    stream.open("cloud.bin", std::ios::binary);
    timing.open("timing.txt");
    timing << std::setprecision(16);
    node.Subscribe("/model/bluerov2_heavy_multibeam_sonar/multibeam_sonar/point_cloud",
                   &Cloud::record, this);
  }

  void PreUpdate(const gz::sim::UpdateInfo &info, gz::sim::EntityComponentManager &) override {
    simNs.store(std::chrono::duration_cast<std::chrono::nanoseconds>(info.simTime).count());
  }
};

GZ_ADD_PLUGIN(Cloud, gz::sim::System, gz::sim::ISystemConfigure, gz::sim::ISystemPreUpdate)
GZ_ADD_PLUGIN_ALIAS(Cloud, "Cloud")
