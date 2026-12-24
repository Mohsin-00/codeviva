<?php
require "config.php";
require "functions.php";

requireOffice();
header("Content-Type: application/json");

$input = json_decode(file_get_contents("php://input"), true);
try {
    $pdo->beginTransaction();
    $statement = $pdo->prepare("INSERT INTO answers (complaint_id, text) VALUES (?, ?)");
    $statement->execute([$input["id"], $input["text"]]);
    if ($input["done"]) {
        $statement = $pdo->prepare("UPDATE complaints SET status = 'done' WHERE id = ?");
        $statement->execute([$input["id"]]);
    }
    $pdo->commit();
    echo json_encode(["saved" => true]);
} catch (Exception $error) {
    $pdo->rollBack();
    http_response_code(500);
    echo json_encode(["error" => $error->getMessage()]);
}
