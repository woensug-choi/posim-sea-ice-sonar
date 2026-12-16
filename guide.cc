#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <optional>
#include <random>
#include <string>
#include <vector>

#include <sdf/Element.hh>
#include <gz/msgs/double.pb.h>
#include <gz/plugin/Register.hh>
#include <gz/sim/EventManager.hh>
#include <gz/sim/Events.hh>
#include <gz/sim/Link.hh>
#include <gz/sim/Model.hh>
#include <gz/sim/System.hh>
#include <gz/sim/Util.hh>
#include <gz/transport/Node.hh>

#include "current.hh"

namespace sim = gz::sim;
using Vec = gz::math::Vector3d;

struct Waypoint {
  Vec position;
  int line;  // Inbound survey line, or -1 during transit.
};

class Guide : public sim::System, public sim::ISystemConfigure,
              public sim::ISystemPreUpdate {
  sim::Link base;
  sim::EventManager *events{};
  gz::transport::Node node;
  std::vector<gz::transport::Node::Publisher> motors;
  std::vector<Waypoint> path;
  size_t target = 1;
  bool explore = false, rolling = false, confirming = false, braking = false;
  double resumeAt = 0;
  std::ofstream log, observations;
  Vec correction{0, 0, 0};
  std::mt19937 rng{20200505};
  std::normal_distribution<double> normal;
  Vec position, bias;
  double trim = -4.4;  // N, initial compensation for displaced seawater.
  double nextLog = 0, nextProgress = 0, speed = 1;

  std::optional<CurrentSensor> current;
  Vec estimate{0, 0, 0};
  double nextSample = 0;
  bool compensate = false;

  static Vec drag(const Vec &q) {
    return {58.42 * q.X() * std::abs(q.X()), 55.137 * q.Y() * std::abs(q.Y()),
            124.818 * q.Z() * std::abs(q.Z())};
  }

  Vec noise(double sigma) {
    return Vec{normal(rng), normal(rng), normal(rng)} * sigma;
  }

  void command(Vec force, Vec torque) {
    // Heavy joint axes in body coordinates. Horizontal motors have
    // 45-degree axes, centered 5 mm aft and 11 mm below the mass center.
    double x = force.X() / std::sqrt(8.);
    double y = force.Y() / std::sqrt(8.);
    double yaw = (torque.Z() + .005 * force.Y()) / (.237 * std::sqrt(8.));
    double down = -force.Z() / 4;
    double roll = (torque.X() - .011 * force.Y()) / (4 * .215);
    double pitch = (torque.Y() + .011 * force.X()) / (4 * .118);
    double thrust[] = {
        -x-y-yaw, -x+y+yaw, x-y+yaw, x+y-yaw,
        down+roll+pitch, down-roll+pitch, down+roll-pitch, down-roll-pitch};
    for (size_t i = 0; i < motors.size(); ++i) {
      gz::msgs::Double msg;
      msg.set_data(std::clamp(thrust[i], -45., 45.));
      motors[i].Publish(msg);
    }
  }

  bool updatePath(const Waypoint &wp) {
    observations.flush();
    std::error_code ec;
    std::filesystem::remove("response.txt", ec);
    const char *command = explore ? "timeout -k 5 90 python3 -m edge_policy"
                                  : "timeout -k 5 90 python3 -m pilot";
    if (ec || !observations || !log || std::system(command) != 0)
      return false;

    std::ifstream response("response.txt");
    if (explore) {
      std::string action;
      char extra;
      if (!(response >> action)) return false;
      if (rolling && action == "confirm") {
        if (confirming || (response >> extra) || !response.eof()) return false;
        confirming = true;
        return true;
      }
      confirming = false;
      if (action == "done") return !(response >> extra) && response.eof();
      double shiftX, shiftY, x, y;
      int line;
      if (action != "move" || path.size() >= 49 ||
          !(response >> shiftX) || !std::isspace(response.peek()) ||
          !(response >> shiftY) || !std::isspace(response.peek()) ||
          !(response >> x) || !std::isspace(response.peek()) ||
          !(response >> y) || !std::isspace(response.peek()) ||
          !(response >> line) || (response >> extra) || !response.eof() ||
          line < -1 || line > 1 || !std::isfinite(shiftX) || !std::isfinite(shiftY) ||
          !std::isfinite(x) || !std::isfinite(y) || std::hypot(x, y) >= 80 ||
          std::hypot(x - wp.position.X(), y - wp.position.Y()) > 18)
        return false;
      for (const auto &previous : path)
        if (previous.position.X() == x && previous.position.Y() == y) return false;

      std::ofstream output("waypoints.txt", std::ios::app);
      output << std::setprecision(17) << x << ' ' << y << " -20.19 " << line << '\n';
      output.close();
      if (!output) return false;
      correction = Vec{shiftX, shiftY, 0};
      path.push_back({Vec{x, y, -20.19}, line});
      return true;
    }
    std::string policy;
    if (!(std::ifstream("policy.txt") >> policy)) return false;
    const bool adjust = policy == "depth" || std::filesystem::exists("adjust-depth");
    double x, y, next, depth = 20.;
    char extra;
    if (!(response >> x) || !std::isspace(response.peek()) ||
        !(response >> y) || !std::isspace(response.peek()) ||
        !(response >> next) ||
        (adjust && (!std::isspace(response.peek()) || !(response >> depth))) ||
        (response >> extra) || !response.eof() ||
        !std::isfinite(depth) || depth < 20 || depth > 22 ||
        !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(next))
      return false;
    const bool center = std::filesystem::exists("center-first");
    const double row = wp.position.Y();
    if (next == 99) return row == (center ? -46 : 46);
    if (next < -46 || next > 46 || wp.line >= 6) return false;
    if (center && row == 46) {
      if (next != -23) return false;
    } else if (center && row < 0) {
      if (next >= row) return false;
    } else if (next <= row || next == -46) {
      return false;
    }

    correction = Vec{x, y, 0};
    double edge = wp.position.X(), z = -depth - .19;
    int line = wp.line + 1;
    std::ofstream output("waypoints.txt", std::ios::app);
    output << std::setprecision(17) << edge << ' ' << next << ' ' << z << " -1\n"
           << -edge << ' ' << next << ' ' << z << " " << line << '\n';
    output.close();
    if (!output) return false;
    path.push_back({Vec{edge, next, z}, -1});
    path.push_back({Vec{-edge, next, z}, line});
    return true;
  }

 public:
  void Configure(const sim::Entity &entity, const std::shared_ptr<const sdf::Element> &config,
                 sim::EntityComponentManager &ecm, sim::EventManager &manager) override {
    events = &manager;
    speed = std::clamp(config->Get<double>("speed", 1.).first, .01, 1.);
    base = sim::Link(sim::Model(entity).LinkByName(ecm, "base_link"));
    base.EnableVelocityChecks(ecm);
    std::ifstream input("waypoints.txt");
    Waypoint wp;
    while (input >> wp.position.X() >> wp.position.Y() >> wp.position.Z() >> wp.line)
      path.push_back(wp);
    log.open("nav.txt");
    if (!input.eof() || path.size() < 2 || !log) {
      std::cerr << "Guide requires waypoints.txt and writable nav.txt\n";
      manager.Emit<sim::events::Stop>();
      return;
    }
    log << std::setprecision(12);
    if (std::filesystem::exists("policy.txt")) {
      std::string policy;
      std::ifstream config("policy.txt");
      config >> policy;
      explore = policy == "explore";
      int interval;
      rolling = explore && (config >> interval) && (interval == 1 || interval == 4);
      observations.open("observations.txt");
      if (!observations) {
        std::cerr << "Guide requires writable observations.txt\n";
        manager.Emit<sim::events::Stop>();
        return;
      }
      observations << std::setprecision(12);
    }
    compensate = std::filesystem::exists("compensate");
    if (compensate || std::filesystem::exists("current.txt")) {
      if (!current.emplace().open(node)) {
        std::cerr << "Guide requires valid current.txt, current publisher and writable current.csv\n";
        manager.Emit<sim::events::Stop>();
        return;
      }
    }
    position = path.front().position;
    bias = noise(.0006);
    std::cout << std::setprecision(12) << "Guide speed " << speed
              << " seed 20200505 initial bias " << bias
              << " m/s, a=exp(-dt/120), b=a*b+0.0006*sqrt(1-a*a)*N(0,1)"
              << " velocity=b+body+0.005*N, angular rate sigma 0.001 rad/s,"
              << " attitude sigma 0.03 deg, pressure sigma 0.015 m" << std::endl;
    for (int i = 1; i <= 8; ++i)
      motors.push_back(node.Advertise<gz::msgs::Double>(
          "/model/bluerov2_heavy_multibeam_sonar/joint/thruster" +
          std::to_string(i) + "_joint/cmd_thrust"));
  }

  void PreUpdate(const sim::UpdateInfo &info, sim::EntityComponentManager &ecm) override {
    if (info.paused || target >= path.size()) return;
    double t = std::chrono::duration<double>(info.simTime).count();
    double dt = std::chrono::duration<double>(info.dt).count();
    // The cached WorldPose may still be zero on the first physics tick.
    const auto truth = sim::worldPose(base.Entity(), ecm);
    if (current && !current->publish(truth.Pos())) {
      std::cerr << "Guide failed to publish current\n";
      events->Emit<sim::events::Stop>();
      return;
    }
    auto v = base.WorldLinearVelocity(ecm);
    auto w = base.WorldAngularVelocity(ecm);
    if (!v || !w || dt <= 0) return;

    // Synthetic continuous inertial-reference velocity lock. Per-axis Gaussian
    // noise in m/s, rad and m. Bias has a 120 s correlation time.
    double a = std::exp(-dt / 120.);
    bias = bias * a + noise(.0006 * std::sqrt(1 - a*a));
    Vec body = truth.Rot().RotateVectorReverse(*v) + bias + noise(.005);
    Vec rates = truth.Rot().RotateVectorReverse(*w) + noise(.001);
    Vec angles = truth.Rot().Euler() + noise(.03 * GZ_PI / 180.);
    gz::math::Quaterniond attitude(angles);
    Vec velocity = attitude.RotateVector(body);
    position += velocity * dt;
    position.Z() = truth.Pos().Z() + .015 * normal(rng);

    const Waypoint wp = path[target];
    const bool logged = t >= nextLog;
    if (logged) {
      log << t << ' ' << position << ' ' << angles << ' ' << wp.line << ' '
          << target << ' ' << truth.Pos() << ' ' << truth.Rot().Euler() << '\n';
      if (observations.is_open())
        observations << t << ' ' << position << ' ' << angles << ' ' << wp.line << ' '
                     << target << '\n';
      nextLog = t + .039;
    }
    if (t >= nextProgress) {
      log.flush();
      std::cout << "Guide t=" << t << " target=" << target << " estimate="
                << position << " bias=" << bias << std::endl;
      nextProgress += 100;
    }
    Vec error = wp.position - position - correction;
    if (rolling && wp.line >= 0) {
      // Check distance during cruise. The target is a sampling station, not a stop.
      const int direction = wp.line == 0 ? 1 : -1;
      if (braking) {
        if (logged && t >= resumeAt && velocity.Length() < .04) {
          std::ofstream("complete.txt") << t << '\n';
          events->Emit<sim::events::Stop>();
          return;
        }
      } else if (logged && (confirming ? t >= resumeAt : direction * error.X() <= 0)) {
        log.flush();
        if (!updatePath(wp)) {
          std::cerr << "Rolling check failed at " << target << '\n';
          events->Emit<sim::events::Stop>();
          return;
        }
        if (confirming) {
          std::cerr << "Confirming transition at " << t << " s\n";
          resumeAt = t + 1.1;
        } else {
          std::cerr << "Guide reached waypoint " << target << " at " << t << " s\n";
          if (target + 1 == path.size()) {
            braking = true;
            resumeAt = t + 1.;
          } else {
            ++target;
          }
        }
      }
      error = path[target].position - position - correction;
      if (braking || confirming) error.X() = 0;
      else if (path[target].line >= 0) error.X() = direction * speed;
    } else if (error.Length() < .12 && velocity.Length() < .18) {
      std::cerr << "Guide reached waypoint " << target << " at " << t << " s\n";
      log.flush();
      ++target;
      if (target == path.size() && observations.is_open() && (explore || wp.line >= 0) &&
          !updatePath(wp)) {
        std::cerr << "Pilot failed or returned an invalid response at waypoint " << target - 1 << '\n';
        events->Emit<sim::events::Stop>();
        return;
      }
      if (target == path.size()) {
        std::ofstream("complete.txt") << t << '\n';
        events->Emit<sim::events::Stop>();
        return;
      }
    }

    // Independent ENU limits recapture cross-track error on axis-aligned legs.
    double u = std::clamp(error.X(), -speed, speed);
    double s = std::clamp(error.Y(), -.7, .7);
    trim = std::clamp(trim + 8 * error.Z() * dt, -30., 30.);
    Vec force(58.42 * u * std::abs(u) + 52 * (u - velocity.X()),
              55.137 * s * std::abs(s) + 52 * (s - velocity.Y()),
              trim + 60 * std::clamp(error.Z(), -.5, .5) - 52 * velocity.Z());
    Vec demand = attitude.RotateVectorReverse(force);
    if (current) {
      const bool sample = t >= nextSample;
      if (sample) {
        Vec water = current->sample(truth.Rot(), *v);
        estimate += (attitude.RotateVector(body - water) - estimate) * (1 - std::exp(-.5 / 3.));
        estimate.Z() = 0;
        nextSample = t + .5 - 1e-6;  // Anchor the sensor to its first valid physics tick.
      }
      Vec added{0, 0, 0};
      if (compensate) {
        Vec q = attitude.RotateVectorReverse(Vec{u, s, 0});
        added = drag(q - attitude.RotateVectorReverse(estimate)) - drag(q);
        demand += added;
      }
      if (sample) current->record(t, body, estimate, added);
    }
    command(demand, angles * -14. - rates * 3.8);
  }
};

GZ_ADD_PLUGIN(Guide, sim::System, sim::ISystemConfigure, sim::ISystemPreUpdate)
GZ_ADD_PLUGIN_ALIAS(Guide, "Guide")
