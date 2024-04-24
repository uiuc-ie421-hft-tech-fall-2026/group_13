#include <gtest/gtest.h>
#include <gmock/gmock.h>
#include <fstream>
#include <ctime>
#include <sstream>
#include "Log.h" // Assuming Log class is defined in Log.h

// Mock class for std::ofstream
class MockOfstream : public std::ofstream {
public:
    MOCK_METHOD2(write, std::ofstream&(const char* s, std::streamsize n));
};

// Test fixture for Log class
class LogTest : public testing::Test {
protected:
    void SetUp() override {
        // Set up code that runs before each test
        logfile.open("test.log");
    }

    void TearDown() override {
        // Tear down code that runs after each test
        logfile.close();
    }

    std::ofstream logfile;
};

TEST_F(LogTest, WriteLogsMessageToFile) {
    // Arrange
    Log log;

    // Redirect std::ofstream to MockOfstream
    std::ofstream& original = log.getFile();
    MockOfstream* mock = static_cast<MockOfstream*>(&original);
    std::stringstream buffer;
    buffer << "Test message";
    EXPECT_CALL(*mock, write(testing::_, testing::_))
        .WillOnce([&](const char* s, std::streamsize n) -> std::ofstream& {
            buffer.write(s, n);
            return buffer;
        });

    // Act
    log.write("Test message");

    // Assert
    EXPECT_EQ(buffer.str(), "Test message\n");
}

int main(int argc, char** argv) {
    testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
