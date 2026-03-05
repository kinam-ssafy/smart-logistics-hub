#include "mqtt_client.h"

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/net/mqtt.h>
#include <zephyr/net/socket.h>

#include <errno.h>
#include <poll.h>
#include <string.h>

#include "config.h"

LOG_MODULE_REGISTER(mqtt_client, LOG_LEVEL_INF);

static struct mqtt_client client_ctx;
static struct sockaddr_storage broker;
static struct pollfd fds[1];

static uint8_t rx_buffer[APP_MQTT_BUFFER_SIZE];
static uint8_t tx_buffer[APP_MQTT_BUFFER_SIZE];

static bool connected;
static uint16_t next_message_id = 1;
static app_mqtt_message_handler_t message_handler;

static void handle_publish(struct mqtt_client *client,
                           const struct mqtt_publish_param *pub) {
  char topic_buf[64];
  size_t topic_len = pub->message.topic.topic.size;
  if (topic_len >= sizeof(topic_buf)) {
    topic_len = sizeof(topic_buf) - 1U;
  }
  memcpy(topic_buf, pub->message.topic.topic.utf8, topic_len);
  topic_buf[topic_len] = '\0';

  char payload_buf[128];
  size_t remaining = pub->message.payload.len;
  size_t copied = 0;

  while (remaining > 0U && copied < sizeof(payload_buf) - 1U) {
    size_t chunk = remaining;
    size_t room = (sizeof(payload_buf) - 1U) - copied;
    if (chunk > room) {
      chunk = room;
    }

    int bytes = mqtt_read_publish_payload(client, payload_buf + copied, chunk);
    if (bytes < 0) {
      LOG_ERR("payload read failed: %d", bytes);
      break;
    }
    if (bytes == 0) {
      break;
    }

    copied += (size_t)bytes;
    remaining -= (size_t)bytes;
  }

  payload_buf[copied] = '\0';
  LOG_INF("RX topic=%s payload=%s", topic_buf, payload_buf);
  if (message_handler) {
    message_handler(topic_buf, payload_buf);
  }

  if (pub->message.topic.qos == MQTT_QOS_1_AT_LEAST_ONCE) {
    struct mqtt_puback_param ack = {
        .message_id = pub->message_id,
    };
    int rc = mqtt_publish_qos1_ack(client, &ack);
    if (rc < 0) {
      LOG_ERR("PUBACK failed: %d", rc);
    }
  } else if (pub->message.topic.qos == MQTT_QOS_2_EXACTLY_ONCE) {
    struct mqtt_pubrec_param rec = {
        .message_id = pub->message_id,
    };
    int rc = mqtt_publish_qos2_receive(client, &rec);
    if (rc < 0) {
      LOG_ERR("PUBREC failed: %d", rc);
    }
  }
}

static void mqtt_evt_handler(struct mqtt_client *const client,
                             const struct mqtt_evt *evt) {
  switch (evt->type) {
  case MQTT_EVT_CONNACK:
    if (evt->result == 0) {
      connected = true;
      LOG_INF("MQTT connected");
    } else {
      LOG_ERR("MQTT connack failed: %d", evt->result);
    }
    break;
  case MQTT_EVT_DISCONNECT:
    connected = false;
    LOG_INF("MQTT disconnected: %d", evt->result);
    break;
  case MQTT_EVT_PUBACK:
    LOG_INF("PUBACK id=%u", evt->param.puback.message_id);
    break;
  case MQTT_EVT_SUBACK:
    LOG_INF("SUBACK id=%u", evt->param.suback.message_id);
    break;
  case MQTT_EVT_PUBLISH:
    handle_publish(client, &evt->param.publish);
    break;
  default:
    break;
  }
}

static int broker_init(void) {
#if defined(CONFIG_NET_IPV4)
  struct sockaddr_in *broker4 = (struct sockaddr_in *)&broker;

  broker4->sin_family = AF_INET;
  broker4->sin_port = htons(SERVER_PORT);

  if (net_addr_pton(AF_INET, SERVER_ADDR, &broker4->sin_addr) < 0) {
    return -EINVAL;
  }

  return 0;
#else
  return -ENOTSUP;
#endif
}

static void client_init(void) {
  mqtt_client_init(&client_ctx);

  client_ctx.broker = &broker;
  client_ctx.evt_cb = mqtt_evt_handler;
  client_ctx.client_id.utf8 = (uint8_t *)MQTT_CLIENTID;
  client_ctx.client_id.size = strlen(MQTT_CLIENTID);
  client_ctx.user_name = NULL;
  client_ctx.password = NULL;
  client_ctx.protocol_version = MQTT_VERSION_3_1_1;
  client_ctx.transport.type = MQTT_TRANSPORT_NON_SECURE;
  client_ctx.rx_buf = rx_buffer;
  client_ctx.rx_buf_size = sizeof(rx_buffer);
  client_ctx.tx_buf = tx_buffer;
  client_ctx.tx_buf_size = sizeof(tx_buffer);
  client_ctx.keepalive = 30U;
  client_ctx.clean_session = 1U;
}

static void prepare_fds(void) {
  fds[0].fd = client_ctx.transport.tcp.sock;
  fds[0].events = POLLIN;
}

static int process_input_once(int timeout_ms) {
  int rc = poll(fds, 1, timeout_ms);

  if (rc < 0) {
    return -errno;
  }
  if (rc == 0) {
    return -ETIMEDOUT;
  }
  if ((fds[0].revents & POLLIN) != 0) {
    return mqtt_input(&client_ctx);
  }

  return 0;
}

static int wait_for_connack(int timeout_ms) {
  int64_t end = k_uptime_get() + timeout_ms;

  while (!connected && k_uptime_get() < end) {
    int rc = process_input_once(200);

    if (rc < 0 && rc != -ETIMEDOUT && rc != -EAGAIN) {
      return rc;
    }

    rc = mqtt_live(&client_ctx);
    if (rc < 0 && rc != -EAGAIN) {
      return rc;
    }
  }

  return connected ? 0 : -ETIMEDOUT;
}

int app_mqtt_publish_once(const char *topic, const char *payload) {
  int rc = app_mqtt_connect();
  if (rc < 0) {
    return rc;
  }

  rc = app_mqtt_publish(topic, payload);
  if (rc < 0) {
    (void)app_mqtt_disconnect();
    return rc;
  }

  return app_mqtt_disconnect();
}

int app_mqtt_connect(void) {
  int rc = broker_init();
  if (rc < 0) {
    LOG_ERR("broker init failed: %d", rc);
    return rc;
  }

  connected = false;
  client_init();

  rc = mqtt_connect(&client_ctx);
  if (rc < 0) {
    LOG_ERR("mqtt_connect failed: %d", rc);
    return rc;
  }

  prepare_fds();

  rc = wait_for_connack(APP_CONNECT_TIMEOUT_MS);
  if (rc < 0) {
    LOG_ERR("connack timeout/error: %d", rc);
    (void)mqtt_disconnect(&client_ctx, NULL);
    return rc;
  }

  return 0;
}

int app_mqtt_publish(const char *topic, const char *payload) {
  if (!topic || !payload) {
    return -EINVAL;
  }

  if (!connected) {
    return -ENOTCONN;
  }

  struct mqtt_publish_param param = {0};

  param.message.topic.qos = MQTT_QOS_0_AT_MOST_ONCE;
  param.message.topic.topic.utf8 = (uint8_t *)topic;
  param.message.topic.topic.size = strlen(topic);
  param.message.payload.data = (uint8_t *)payload;
  param.message.payload.len = strlen(payload);
  param.message_id = next_message_id++;
  param.dup_flag = 0U;
  param.retain_flag = 0U;

  int rc = mqtt_publish(&client_ctx, &param);
  if (rc < 0) {
    LOG_ERR("mqtt_publish failed: %d", rc);
    return rc;
  }

  LOG_INF("Published topic=%s payload=%s", topic, payload);

  (void)process_input_once(200);
  (void)mqtt_live(&client_ctx);
  return 0;
}

int app_mqtt_subscribe(const char *topic, enum mqtt_qos qos) {
  if (!topic) {
    return -EINVAL;
  }

  if (!connected) {
    return -ENOTCONN;
  }

  struct mqtt_topic sub_topic = {
      .topic =
          {
              .utf8 = (uint8_t *)topic,
              .size = strlen(topic),
          },
      .qos = qos,
  };
  struct mqtt_subscription_list sub_list = {
      .list = &sub_topic,
      .list_count = 1U,
      .message_id = next_message_id++,
  };

  int rc = mqtt_subscribe(&client_ctx, &sub_list);
  if (rc < 0) {
    LOG_ERR("mqtt_subscribe failed: %d", rc);
    return rc;
  }

  LOG_INF("Subscribed topic=%s qos=%d", topic, qos);
  return 0;
}

int app_mqtt_process(int timeout_ms) {
  if (!connected) {
    return -ENOTCONN;
  }

  int rc = process_input_once(timeout_ms);
  if (rc < 0 && rc != -ETIMEDOUT && rc != -EAGAIN) {
    return rc;
  }

  rc = mqtt_live(&client_ctx);
  if (rc < 0 && rc != -EAGAIN) {
    return rc;
  }

  return 0;
}

int app_mqtt_disconnect(void) {
  if (!connected) {
    return 0;
  }

  int rc = mqtt_disconnect(&client_ctx, NULL);
  if (rc < 0) {
    LOG_ERR("mqtt_disconnect failed: %d", rc);
    return rc;
  }

  connected = false;
  return 0;
}

void app_mqtt_set_message_handler(app_mqtt_message_handler_t handler) {
  message_handler = handler;
}
