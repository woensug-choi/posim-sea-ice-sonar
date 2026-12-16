#pragma once

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <random>
#include <vector>
#include <gz/math/Pose3.hh>
#include <gz/msgs/vector3d.pb.h>
#include <gz/transport/Node.hh>

// Simulation and instrumentation only. Control sees the water-track sample.
class CurrentSensor {
  using Vec = gz::math::Vector3d;
  static constexpr int n = 141;
  std::vector<Vec> field;
  gz::transport::Node::Publisher publisher;
  std::mt19937 rng{20200506};
  std::normal_distribution<double> noise{0., .01};
  std::ofstream log;
  Vec flow, water;

  Vec lookup(const Vec &p) const {
    double x = std::clamp((p.X() + 350.) / 5., 0., double(n - 1));
    double y = std::clamp((p.Y() + 350.) / 5., 0., double(n - 1));
    int i = std::min(int(x), n - 2), j = std::min(int(y), n - 2);
    auto row = [&](int r) {
      int k = r * n + i;
      return field[k] * (1 - (x - i)) + field[k + 1] * (x - i);
    };
    return row(j) * (1 - (y - j)) + row(j + 1) * (y - j);
  }

 public:
  bool open(gz::transport::Node &node) {
    std::ifstream input("current.txt");
    int count;
    double x, y, step;
    if (!(input >> count >> x >> y >> step) ||
        count != n || x != -350 || y != -350 || step != 5) return false;
    field.resize(n * n);
    for (auto &v : field) {
      if (!(input >> v.X() >> v.Y()) ||
          !std::isfinite(v.X()) || !std::isfinite(v.Y())) return false;
      v.Z() = 0;
    }
    char extra;
    if ((input >> extra) || !input.eof()) return false;
    publisher = node.Advertise<gz::msgs::Vector3d>("/ocean_current");
    log.open("current.csv");
    log << std::setprecision(12)
        << "t,ice_body_x,ice_body_y,ice_body_z,water_body_x,water_body_y,water_body_z,"
           "true_x,true_y,est_x,est_y,fx,fy,fz,connected\n";
    return publisher.Valid() && log.good();
  }

  bool publish(const Vec &position) {
    flow = lookup(position);
    gz::msgs::Vector3d msg;
    msg.set_x(flow.X());
    msg.set_y(flow.Y());
    msg.set_z(0);
    return publisher.Publish(msg);
  }

  Vec sample(const gz::math::Quaterniond &rotation, const Vec &velocity) {
    water = rotation.RotateVectorReverse(velocity - flow)
          + Vec{noise(rng), noise(rng), noise(rng)};
    return water;
  }

  void record(double t, const Vec &ice, const Vec &estimate, const Vec &added) {
    log << t << ',' << ice.X() << ',' << ice.Y() << ',' << ice.Z()
        << ',' << water.X() << ',' << water.Y() << ',' << water.Z()
        << ',' << flow.X() << ',' << flow.Y() << ',' << estimate.X() << ',' << estimate.Y()
        << ',' << added.X() << ',' << added.Y() << ',' << added.Z()
        << ',' << publisher.HasConnections() << std::endl;
  }
};
