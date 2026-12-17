# Imagen del servidor Eureka (igual que la de los demás servicios, sección 7 de docs/guia-inicio.md).
FROM eclipse-temurin:21-jdk AS build
WORKDIR /app
COPY . .
RUN sh ./mvnw -q -DskipTests package

FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=build /app/target/*.jar app.jar
EXPOSE 8761
ENTRYPOINT ["java", "-jar", "app.jar"]
