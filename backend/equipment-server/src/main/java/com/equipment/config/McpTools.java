package com.equipment.config;

import com.equipment.service.BusinessTools;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.modelcontextprotocol.common.McpTransportContext;
import io.modelcontextprotocol.json.jackson2.JacksonMcpJsonMapper;
import io.modelcontextprotocol.server.McpStatelessServerFeatures.SyncToolSpecification;
import io.modelcontextprotocol.server.transport.WebMvcStatelessServerTransport;
import io.modelcontextprotocol.spec.McpSchema.*;
import org.springframework.context.annotation.*;
import java.util.*;

@Configuration
public class McpTools {
    @Bean
    WebMvcStatelessServerTransport webMvcStatelessServerTransport(ObjectMapper json) {
        return WebMvcStatelessServerTransport.builder().jsonMapper(new JacksonMcpJsonMapper(json))
                .messageEndpoint("/mcp").contextExtractor(req -> McpTransportContext.create(
                        Map.of("grant",req.servletRequest().getAttribute("grant")))).build();
    }

    @Bean
    List<SyncToolSpecification> maintenanceTools(BusinessTools tools, ObjectMapper json, io.micrometer.core.instrument.MeterRegistry metrics) {
        return List.of(
            spec("get_device_info", "查询设备编号、类型和运行状态","device",tools,json,metrics),
            spec("search_maintenance_history","最近五条已完成维修记录","device",tools,json,metrics),
            spec("query_spare_parts","按设备查备件及可用数量","device",tools,json,metrics),
            spec("get_repair_order","查询工单详情与状态","order",tools,json,metrics),
            spec("create_repair_order","仅消费当前用户已确认且未过期的工单草稿","draft",tools,json,metrics));
    }

    private SyncToolSpecification spec(String name, String description, String field,
                                       BusinessTools tools, ObjectMapper json, io.micrometer.core.instrument.MeterRegistry metrics) {
        boolean write = field.equals("draft");
        JsonSchema schema = new JsonSchema("object",Map.of(field,write ?
                Map.of("type","string","format","uuid") : Map.of("type","integer","minimum",1)),
                List.of(field),false,null,null);
        Tool tool = Tool.builder().name(name).description(description).inputSchema(schema).build();
        return new SyncToolSpecification(tool,(ctx,req) -> {
            long start=System.nanoTime();
            boolean ok=false;
            try {
                var args = req.arguments();
                if (!args.keySet().equals(Set.of(field))) throw new IllegalArgumentException();
                Object v = args.get(field);
                if (!write && !(v instanceof Integer || v instanceof Long)) throw new IllegalArgumentException();
                var g = (AgentSecurity.Delegation)ctx.get("grant");
                if (field.equals("device") && ((Number)v).longValue() != g.device()) throw new IllegalArgumentException();
                Object result = tools.invoke(g,name,v);
                ok=true;
                org.slf4j.LoggerFactory.getLogger(McpTools.class).info(
                        "request_id={} trace_id={} session_id={} actor={} tool={} success=true",
                        g.trace(),g.trace(),g.session(),g.actor(),name);
                return CallToolResult.builder().addTextContent(json.writeValueAsString(result)).isError(false).build();
            } catch (Exception ex) {
                org.slf4j.LoggerFactory.getLogger(McpTools.class).warn("tool={} failure={}",name,ex.getClass().getSimpleName());
                return CallToolResult.builder().addTextContent("工具调用被拒绝或数据不可用").isError(true).build();
            } finally {
                metrics.timer("maintenance.mcp.tool","name",name,"outcome",ok?"ok":"error")
                        .record(System.nanoTime()-start,java.util.concurrent.TimeUnit.NANOSECONDS);
            }
        });
    }
}
