#include <stella_vslam/system.h>
#include <stella_vslam/config.h>
#include <stella_vslam/publish/frame_publisher.h>
#include <stella_vslam/publish/map_publisher.h>
#include <stella_vslam/data/landmark.h>
#include <stella_vslam/data/keyframe.h>
#include <opencv2/imgcodecs.hpp>
#include <chrono>
#include <csignal>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <thread>
#include <vector>
#include <algorithm>
#include <cmath>
#include <deque>
#include <cstdlib>

namespace fs = std::filesystem;
volatile std::sig_atomic_t stopped = 0;
void stop(int) { stopped = 1; }

double now_seconds() {
    return std::chrono::duration<double>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

int main(int argc, char** argv) {
    const bool ordered = argc == 3 && std::string(argv[1]) == "--ordered-input";
    if (argc != 1 && !ordered) {
        std::cerr << "Usage: tello_live_slam [--ordered-input PATH]\n";
        return 2;
    }
    const std::string input_path = ordered ? argv[2] : "live/frame.bin";
    std::signal(SIGINT, stop);
    std::signal(SIGTERM, stop);
    fs::create_directories("live");
    auto cfg = std::make_shared<stella_vslam::config>(
        "assets/tello_320_dense.yaml");
    const auto expected_width=cfg->yaml_node_["Camera"]["cols"].as<unsigned int>();
    const auto expected_height=cfg->yaml_node_["Camera"]["rows"].as<unsigned int>();
    stella_vslam::system slam(cfg, "assets/orb_vocab.fbow");
    slam.startup();
    double previous = -1, last_export = 0;
    std::streamoff offset = 0;
    size_t processed_frames = 0;
    size_t tracked_frames=0,lost_frames=0,tracking_losses=0;
    std::string previous_state;
    double total_feed_seconds=0;
    double last_progress = 0, feed_seconds = 0;
    auto progress = [&]() {
        const double wall = now_seconds();
        if (wall - last_progress < 0.5) return;
        last_progress = wall;
        size_t expected = 0;
        std::ifstream finished("live/slam-input.done");
        const bool has_end = bool(finished >> expected);
        const bool complete = ordered && has_end && processed_frames >= expected;
        std::ofstream output("live/slam-status.tmp");
        output << "{\"timestamp\":" << std::setprecision(16) << wall
               << ",\"ordered\":" << (ordered ? "true" : "false")
               << ",\"processed_frames\":" << processed_frames
               << ",\"expected_frames\":" << expected
               << ",\"last_feed_seconds\":" << feed_seconds
               << ",\"tracked_frames\":" << tracked_frames
               << ",\"lost_frames\":" << lost_frames
               << ",\"tracking_losses\":" << tracking_losses
               << ",\"width\":" << expected_width << ",\"height\":" << expected_height
               << ",\"mean_feed_seconds\":" << (processed_frames ? total_feed_seconds/processed_frames : 0)
               << ",\"state\":" << std::quoted(complete ? "finished" : "processing") << "}";
        output.close();
        fs::rename("live/slam-status.tmp", "live/slam-status.json");
    };
    std::cout << "Waiting for live ROS frames. Ctrl+C stops SLAM.\n";

    fs::create_directories("live/observations");
    std::deque<std::string> observation_files;
    std::vector<std::pair<double,std::string>> tracking_history;
    double last_tracked_timestamp=0;
    try {
        while (!stopped) {
            std::ifstream input(input_path, std::ios::binary);
            if (ordered) input.seekg(offset);
            double timestamp = 0;
            uint32_t width = 0, height = 0;
            input.read(reinterpret_cast<char*>(&timestamp), 8);
            input.read(reinterpret_cast<char*>(&width), 4);
            input.read(reinterpret_cast<char*>(&height), 4);
            const double now = now_seconds();

            if (!input || width != expected_width || height != expected_height ||
                (!ordered && (timestamp <= previous || now - timestamp > 2 ||
                timestamp > now + 1))) {
                progress();
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
                continue;
            }

            cv::Mat frame(height, width, CV_8UC3);
            input.read(reinterpret_cast<char*>(frame.data), width*height*3);
            if (!input) {
                progress();
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
                continue;
            }
            previous = timestamp;
            const auto feed_start = std::chrono::steady_clock::now();
            const auto tracked_pose=slam.feed_monocular_frame(frame, timestamp);
            feed_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now()-feed_start).count();
            ++processed_frames;
            total_feed_seconds+=feed_seconds;
            if (ordered) offset += 16 + width*height*3;

            // Exact-frame original-image keypoints paired with stable landmark IDs.
            // IDs are resolved against current map coordinates by the floor-plan worker.
            const auto frame_publisher = slam.get_frame_publisher();
            const auto tracking_state=frame_publisher->get_tracking_state();
            if(tracking_state=="Tracking")++tracked_frames;else ++lost_frames;
            if(previous_state=="Tracking" && tracking_state!="Tracking")++tracking_losses;
            previous_state=tracking_state;
            progress();
            if (tracking_history.empty() || tracking_history.back().second != tracking_state) {
                tracking_history.emplace_back(timestamp,tracking_state);
            }
            if (tracking_state == "Tracking" && tracked_pose && tracked_pose->allFinite()) {
                last_tracked_timestamp=timestamp;
                const auto associations = frame_publisher->get_keypoints_and_landmarks();
                std::vector<std::shared_ptr<stella_vslam::data::keyframe>> current_cameras;
                slam.get_map_publisher()->get_keyframes(current_cameras);
                double observation_origin=timestamp;
                for (const auto& camera:current_cameras) if (!camera->will_be_erased()) observation_origin=std::min(observation_origin,camera->timestamp_);
                const auto name = "live/observations/" + std::to_string(std::llround(timestamp*1e6)) + ".json";
                std::ofstream observations(name + ".tmp");
                observations << std::setprecision(16) << "{\"map_origin\":" << observation_origin << ",\"source_stamp\":" << timestamp << ",\"camera_to_world\":[";
                for(int row=0;row<4;++row) { if(row) observations << ","; observations << "[";
                    for(int col=0;col<4;++col) { if(col) observations << ","; observations << (*tracked_pose)(row,col); }
                    observations << "]"; }
                observations << "],\"features\":[";
                bool first_feature = true;
                for (size_t i=0; i<std::min(associations.first.size(), associations.second.size()); ++i) {
                    const auto& landmark = associations.second[i];
                    if (!landmark || landmark->will_be_erased()) continue;
                    const auto uv = associations.first[i].pt;
                    if (!first_feature) observations << ",";
                    first_feature = false;
                    observations << "[" << landmark->id_ << "," << uv.x << "," << uv.y << "]";
                }
                observations << "]}"; observations.close();
                fs::rename(name + ".tmp", name);
                observation_files.push_back(name);
                const auto archive_mapping=std::getenv("TELLO_ARCHIVE_MAPPING");
                if ((!archive_mapping || std::strcmp(archive_mapping,"1")!=0) && observation_files.size()>2048) { fs::remove(observation_files.front()); observation_files.pop_front(); }
            }

            size_t ordered_expected=0;
            std::ifstream ordered_end("live/slam-input.done");
            const bool ordered_complete=ordered && bool(ordered_end >> ordered_expected) && processed_frames>=ordered_expected;
            if (now - last_export < 1 && !ordered_complete) continue;
            last_export = now;

            auto publisher = slam.get_map_publisher();
            std::vector<std::shared_ptr<stella_vslam::data::landmark>> points;
            std::set<std::shared_ptr<stella_vslam::data::landmark>> local;
            std::vector<std::shared_ptr<stella_vslam::data::keyframe>> cameras;
            publisher->get_landmarks(points, local);
            publisher->get_keyframes(cameras);
            const auto state = slam.get_frame_publisher()->get_tracking_state();

            std::ofstream output("live/map.tmp");
            output << std::setprecision(16)
                   << "{\"timestamp\":" << (ordered ? now : timestamp)
                   << ",\"frame_timestamp\":" << timestamp
                   << ",\"processed_frames\":" << processed_frames
                   << ",\"tracked_frames\":" << tracked_frames
                   << ",\"untracked_frames\":" << lost_frames
                   << ",\"tracking_losses\":" << tracking_losses
                   << ",\"image_width\":" << width << ",\"image_height\":" << height
                   << ",\"mean_feed_seconds\":" << total_feed_seconds/processed_frames
                   << ",\"ordered\":" << (ordered ? "true" : "false")
                   << ",\"state\":" << std::quoted(state)
                   << ",\"points\":[";
            bool first = true;
            std::vector<unsigned int> exported_ids;
            std::vector<cv::Mat> exported_descriptors;
            for (auto& point : points) {
                if (point->will_be_erased()) continue;
                const auto p = point->get_pos_in_world();
                if (!p.allFinite()) continue;
                if (!first) output << ",";
                first = false;
                output << "[" << p(0) << "," << p(1) << "," << p(2) << "]";
                exported_ids.push_back(point->id_);
                exported_descriptors.push_back(point->has_representative_descriptor() ? point->get_descriptor().clone() : cv::Mat());
            }
            output << "],\"landmark_ids\":[";
            first = true;
            for (const auto id : exported_ids) {
                if (!first) output << ",";
                first = false; output << id;
            }
            output << "],\"landmark_descriptors\":[";
            for (size_t i=0;i<exported_descriptors.size();++i) {
                if (i) output << ",";
                const auto& desc=exported_descriptors[i];
                if (desc.empty() || desc.type()!=CV_8U || desc.total()!=32) { output << "null"; continue; }
                output << "[";
                for (int j=0;j<32;++j) { if(j) output << ","; output << static_cast<unsigned int>(desc.ptr<unsigned char>()[j]); }
                output << "]";
            }
            output << "],\"cameras\":[";
            std::sort(cameras.begin(), cameras.end(), [](const auto& a, const auto& b) {
                return a->id_ < b->id_;
            });
            first = true;
            std::vector<double> camera_times;
            std::vector<stella_vslam::Mat44_t> camera_poses;
            for (auto& camera : cameras) {
                if (camera->will_be_erased()) continue;
                const auto p = camera->get_trans_wc();
                if (!p.allFinite()) continue;
                if (!first) output << ",";
                first = false;
                output << "[" << p(0) << "," << p(1) << "," << p(2) << "]";
                camera_times.push_back(camera->timestamp_);
                camera_poses.push_back(camera->get_pose_wc());
            }
            output << "],\"camera_times\":[";
            for (size_t i=0;i<camera_times.size();++i) { if(i) output << ","; output << camera_times[i]; }
            output << "],\"camera_poses\":[";
            for(size_t i=0;i<camera_poses.size();++i) { if(i) output << ","; output << "[";
                for(int row=0;row<4;++row) { if(row) output << ","; output << "[";
                    for(int col=0;col<4;++col) { if(col) output << ","; output << camera_poses[i](row,col); }
                    output << "]"; } output << "]"; }
            output << "],\"tracking_history\":[";
            for (size_t i=0;i<tracking_history.size();++i) {
                if(i) output << ",";
                output << "[" << tracking_history[i].first << "," << std::quoted(tracking_history[i].second) << "]";
            }
            output << "],\"last_tracked_timestamp\":" << last_tracked_timestamp
                   << ",\"map_origin\":" << (cameras.empty() ? 0 : cameras.front()->timestamp_) << "}";
            output.close();
            fs::rename("live/map.tmp", "live/map.json");

            const auto annotated = slam.get_frame_publisher()->draw_frame();
            if (!annotated.empty()) {
                cv::imwrite("live/preview.tmp.jpg", annotated);
                fs::rename("live/preview.tmp.jpg", "live/preview.jpg");
            }
            std::cout << state << " | keyframes: " << cameras.size()
                      << " | landmarks: " << points.size() << std::endl;
            if (ordered_complete && std::getenv("TELLO_SLAM_OFFLINE_JOB")) break;
        }
    } catch (const std::exception& error) {
        std::cerr << "Live SLAM error: " << error.what() << std::endl;
        slam.shutdown();
        return 1;
    }

    slam.shutdown();
    slam.save_map_database("live/session.msg");
    std::cout << "Saved live/session.msg\n";
}
