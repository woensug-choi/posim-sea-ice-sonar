#include <filesystem>
#include <fstream>
#include <iostream>
#include <gz/msgs/pointcloud_packed.pb.h>
#include <gz/plugin/RegisterMore.hh>
#include <gz/sim/System.hh>
#include <gz/transport/Node.hh>

// Record the middle elevation row, in the upward sensor's own XYZ frame.
class Cloud : public gz::sim::System, public gz::sim::ISystemConfigure {
  std::ofstream stream;
  bool pilot = false;
  gz::transport::Node node;

  void record(const gz::msgs::PointCloudPacked &msg) {
    if (msg.width() != 480 || msg.height() != 3 || msg.is_bigendian() ||
        msg.field_size() < 3 || msg.field(0).offset() != 0 ||
        msg.field(1).offset() != 4 || msg.field(2).offset() != 8 ||
        msg.data().size() != 3 * msg.row_step()) {
      std::cerr << "Unexpected multibeam cloud layout\n";
      return;
    }
    const auto &stamp = msg.header().stamp();
    double time = stamp.sec() + stamp.nsec() * 1.e-9;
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
    node.Subscribe("/model/bluerov2_heavy_multibeam_sonar/multibeam_sonar/point_cloud",
                   &Cloud::record, this);
  }
};

GZ_ADD_PLUGIN(Cloud, gz::sim::System, gz::sim::ISystemConfigure)
GZ_ADD_PLUGIN_ALIAS(Cloud, "Cloud")
