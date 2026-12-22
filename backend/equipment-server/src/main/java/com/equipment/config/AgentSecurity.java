package com.equipment.config;

import com.equipment.interceptor.JwtInterceptor;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import org.springframework.context.annotation.*;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.*;
import org.springframework.security.web.authentication.AnonymousAuthenticationFilter;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;
import java.io.IOException;
import java.util.*;
import com.equipment.modules.approval.GrantStore;

@Configuration
public class AgentSecurity {
    public record Delegation(long actor, UUID session, UUID approved, String digest, long device, String role, UUID trace, long expires) {}
    private final GrantStore grants;
    @org.springframework.beans.factory.annotation.Value("${MONITOR_TOKEN:}")
    private String monitorToken;


    public AgentSecurity(GrantStore grants) { this.grants = grants; }

    public String issue(long actor, UUID session, UUID approved, String digest, long device, String role, UUID trace) {
        return grants.issue(new Delegation(actor, session, approved, digest, device, role, trace,
                System.currentTimeMillis() + 90000));
    }

    public void revoke(String token) { grants.revoke(token); }

    @Bean
    SecurityFilterChain security(HttpSecurity http, JwtInterceptor jwt) throws Exception {
        return http.csrf(c -> c.disable()).cors(c -> {})
                .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(a -> a
                    .dispatcherTypeMatchers(DispatcherType.ASYNC, DispatcherType.ERROR).permitAll()
                    .requestMatchers("/auth/login","/health").permitAll()
                    .requestMatchers("/mcp","/internal/draft","/internal/receipt").hasRole("AGENT")
                    .requestMatchers("/actuator/prometheus").hasAnyRole("MONITOR","ADMIN")
                    .requestMatchers("/knowledge-vector/**", "/parts/save","/work-order/*/feedback/review","/actuator/**").hasRole("ADMIN")
                    .requestMatchers(org.springframework.http.HttpMethod.DELETE, "/**").hasRole("ADMIN")
                    .requestMatchers("/agent/stream").hasAnyRole("WORKER","ADMIN","VIEWER")
                    .requestMatchers(org.springframework.http.HttpMethod.GET,"/equipment/**","/work-order/**","/parts/**")
                        .hasAnyRole("WORKER","ADMIN","VIEWER")
                    .anyRequest().hasAnyRole("WORKER","ADMIN"))
                .addFilterBefore(new OncePerRequestFilter() {
                    @Override protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res,
                                                              FilterChain chain) throws IOException, ServletException {
                        String path = req.getServletPath();
                        if (path.equals("/health") || path.equals("/auth/login") || req.getMethod().equals("OPTIONS")) {
                            chain.doFilter(req,res);
                            return;
                        }
                        String role;
                        if (path.equals("/actuator/prometheus") && !monitorToken.isBlank()
                                && ("Bearer "+monitorToken).equals(req.getHeader("Authorization"))) {
                            role = "MONITOR";
                            req.setAttribute("actor", "metrics");
                        } else if (path.equals("/mcp") || path.equals("/internal/draft") || path.equals("/internal/receipt")) {
                            Delegation g = grants.get(Objects.toString(req.getHeader("X-Grant"), ""));
                            if (g == null || g.expires() <= System.currentTimeMillis()) { res.sendError(403); return; }
                            req.setAttribute("grant", g);
                            req.setAttribute("actor", g.actor());
                            role = "AGENT";
                        } else {
                            try { if (!jwt.preHandle(req,res,null)) return; }
                            catch (Exception ex) { res.sendError(401); return; }
                            role = (String) req.getAttribute("role");
                        }
                        SecurityContextHolder.getContext().setAuthentication(new UsernamePasswordAuthenticationToken(
                                req.getAttribute("actor"), null, List.of(new SimpleGrantedAuthority("ROLE_"+role))));
                        chain.doFilter(req,res);
                    }
                }, AnonymousAuthenticationFilter.class).build();
    }
}
