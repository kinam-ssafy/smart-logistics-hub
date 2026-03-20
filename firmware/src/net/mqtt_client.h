#pragma once

#include <zephyr/net/mqtt.h>

typedef void (*app_mqtt_message_handler_t)(const char *topic,
                                           const char *payload);

int app_mqtt_connect(void);
int app_mqtt_subscribe(const char *topic, enum mqtt_qos qos);
int app_mqtt_publish(const char *topic, const char *payload);
int app_mqtt_process(int timeout_ms);
int app_mqtt_disconnect(void);
int app_mqtt_publish_once(const char *topic, const char *payload);
void app_mqtt_set_message_handler(app_mqtt_message_handler_t handler);
